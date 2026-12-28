"""Thin wrapper around spotipy. Uses PKCE, so only a Client ID is needed (no secret)."""

from __future__ import annotations

import logging
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import requests
import spotipy
from spotipy.cache_handler import CacheFileHandler
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import (RequestHandler, SpotifyOauthError, SpotifyPKCE, SpotifyStateError,
                            start_local_http_server)

from .config import TOKEN_CACHE

log = logging.getLogger(__name__)

SCOPES = [
    "playlist-read-private",
    "playlist-read-collaborative",
    "playlist-modify-public",
    "playlist-modify-private",
    "user-read-currently-playing",
    "user-read-playback-state",
    "user-modify-playback-state",
    "user-library-read",
    "user-library-modify",
]


LOGIN_WAIT_S = 300  # how long to wait for the login in the browser


class LoginStopped(Exception):
    """Cancelled in the app, or nobody finished it in the browser."""


class NoDevice(Exception):
    """No Spotify client is running anywhere."""


class _BackgroundPKCE(SpotifyPKCE):
    """Auth manager for background calls: never opens a browser and waits for a login
    (spotipy's default when the token is unusable), because that would block forever."""

    def get_authorization_code(self, response=None):
        if response:
            return super().get_authorization_code(response)
        raise SpotifyOauthError("Login required", error="login_required")


class _RedirectHandler(RequestHandler):
    timeout = 3  # browsers open spare connections and send nothing over them


class _LoginPKCE(SpotifyPKCE):
    """Interactive login. spotipy waits for exactly one request, for ever: closing the browser tab left
    the Connect button dead until the next start, and a request for the page's icon broke the login."""

    stop = threading.Event()

    def _get_auth_response_local_server(self, redirect_port):
        server = start_local_http_server(redirect_port, _RedirectHandler)
        server.timeout, server.state = 0.3, None
        end = time.monotonic() + LOGIN_WAIT_S
        try:
            self._open_auth_url()
            while server.auth_code is None and server.error is None:
                if self.stop.is_set():
                    raise LoginStopped("cancelled")
                if time.monotonic() > end:
                    raise LoginStopped("no answer from the browser")
                server.handle_request()
        finally:
            server.server_close()
        if server.error is not None:
            raise SpotifyOauthError(f"Received error from OAuth server: {server.error}")
        if self.state is not None and server.state != self.state:
            raise SpotifyStateError(self.state, server.state)
        return server.auth_code


@dataclass
class Playback:
    is_playing: bool
    title: str
    artist: str
    uri: str | None
    track_id: str | None  # only set for music tracks (not episodes/ads)
    shuffle: bool
    repeat: str  # off | context | track
    image_url: str | None = None
    progress_ms: int = 0
    duration_ms: int = 0
    url: str | None = None                       # open.spotify.com link of the song / episode
    artists: list = field(default_factory=list)  # [(name, spotify: uri, open.spotify.com url)]


def _pick_image(images: list | None, min_px: int = 120) -> str | None:
    """Smallest cover that is at least min_px wide (Spotify lists them largest first)."""
    if not images:
        return None
    ok = [i for i in images if (i.get("width") or 0) >= min_px]
    return (ok[-1] if ok else images[0]).get("url")


class SpotifyClient:
    def __init__(self, client_id: str, redirect_uri: str) -> None:
        self.client_id = client_id
        self.redirect_uri = redirect_uri
        TOKEN_CACHE.parent.mkdir(parents=True, exist_ok=True)
        self.auth = _BackgroundPKCE(**self._auth_args())
        # A plain Session = no urllib3 retry adapter. spotipy's default one obeys Retry-After
        # on 429 replies and can sleep for minutes, silently freezing everything.
        self.sp = spotipy.Spotify(auth_manager=self.auth, requests_session=requests.Session(), requests_timeout=8)
        self._token_lock = threading.Lock()
        self._user_name: str | None = None
        self._user_id: str | None = None
        self.user_image: str | None = None
        self._use_old: dict[str, bool] = {}  # endpoint -> only its old version works

    # ---- auth -------------------------------------------------------------

    def _auth_args(self) -> dict:
        return dict(
            client_id=self.client_id,
            redirect_uri=self.redirect_uri,
            scope=" ".join(SCOPES),
            cache_handler=CacheFileHandler(cache_path=str(TOKEN_CACHE)),
            open_browser=True,
        )

    def has_token(self) -> bool:
        """True if a usable token is cached (refreshing it if needed).
        A revoked refresh token deletes the cache instead of crashing (the original app's bug).
        Network errors propagate so a flaky connection does not log you out."""
        with self._token_lock:  # a refresh token works once: two threads must not both use it
            token = self.auth.cache_handler.get_cached_token()
            if not token:
                return False
            try:
                return self.auth.validate_token(token) is not None
            except SpotifyOauthError as e:
                if e.error not in ("invalid_grant", "invalid_client", "login_required"):
                    raise requests.ConnectionError(f"Spotify's login server: {e}") from e  # its trouble, not ours
                log.warning("Stored login is no longer valid (%s); please log in again", e)
                self.logout()
                return False

    def login(self, stop: threading.Event | None = None) -> str:
        """Opens the browser and waits for the redirect on 127.0.0.1. Blocks; run in a thread.
        Setting `stop` ends the wait (LoginStopped)."""
        auth = _LoginPKCE(**self._auth_args())
        auth.stop = stop or threading.Event()
        auth.get_access_token()  # interactive; writes the shared cache
        self._user_name = None
        return self.user_name()

    def logout(self) -> None:
        try:
            TOKEN_CACHE.unlink()
        except FileNotFoundError:
            pass
        self._user_name = self._user_id = None

    def user_name(self) -> str:
        if self._user_name is None:
            me = self.sp.current_user()
            self._user_id = me["id"]
            self._user_name = me.get("display_name") or me["id"]
            self.user_image = _pick_image(me.get("images"), 64)
        return self._user_name

    def user_id(self) -> str:
        self.user_name()
        return self._user_id  # type: ignore[return-value]

    # ---- reading ----------------------------------------------------------

    def playback(self) -> Playback | None:
        pb = self.sp.current_playback(additional_types="episode")
        if not pb:
            return None
        item = pb.get("item")
        title, artist, track_id, image = "", "", None, None
        links: list = []
        if item and item.get("type") == "track":
            title = item.get("name", "")
            artist = ", ".join(a["name"] for a in item.get("artists", []))
            links = [(a["name"], a.get("uri"), (a.get("external_urls") or {}).get("spotify"))
                     for a in item.get("artists", [])]
            track_id = item.get("id")
            image = _pick_image((item.get("album") or {}).get("images"))
        elif item and item.get("type") == "episode":
            title = item.get("name", "")
            show = item.get("show") or {}
            artist = show.get("name", "")
            links = [(artist, show.get("uri"), (show.get("external_urls") or {}).get("spotify"))]
            image = _pick_image(item.get("images") or show.get("images"))
        elif pb.get("currently_playing_type") == "ad":
            title, artist = "Advertisement", "Spotify"
        return Playback(
            is_playing=bool(pb.get("is_playing")),
            title=title,
            artist=artist,
            uri=item.get("uri") if item else None,
            track_id=track_id,
            shuffle=bool(pb.get("shuffle_state")),
            repeat=pb.get("repeat_state") or "off",
            image_url=image,
            progress_ms=int(pb.get("progress_ms") or 0),
            duration_ms=int((item or {}).get("duration_ms") or 0),
            url=((item or {}).get("external_urls") or {}).get("spotify"),
            artists=links,
        )

    def playlists(self) -> list[dict]:
        me = self.user_id()
        out: list[dict] = []
        page = self.sp.current_user_playlists(limit=50)
        while page:
            for p in page.get("items") or []:
                if not p:
                    continue
                out.append({
                    "id": p["id"],
                    "name": p.get("name") or "(untitled)",
                    "editable": (p.get("owner") or {}).get("id") == me or bool(p.get("collaborative")),
                })
            page = self.sp.next(page) if page.get("next") else None
        return out

    # ---- actions ----------------------------------------------------------

    def _on_device(self, call: Callable[[str | None], object]):
        """Run a playback call; if Spotify says there is no active device (404),
        pick one (this PC first, matched by hostname like the original app) and retry."""
        try:
            return call(None)
        except SpotifyException as e:
            if e.http_status != 404:
                raise
        device = self._pick_device()
        if device is None:
            raise NoDevice()
        return call(device)

    def _pick_device(self) -> str | None:
        devices = (self.sp.devices() or {}).get("devices") or []
        host = socket.gethostname().lower()
        for d in devices:
            if (d.get("name") or "").lower() == host:
                return d["id"]
        for d in devices:
            if d.get("type") == "Computer":
                return d["id"]
        return devices[0]["id"] if devices else None

    def play(self) -> None:
        self._on_device(lambda d: self.sp.start_playback(device_id=d))

    def pause(self) -> None:
        self.sp.pause_playback()

    def next(self) -> None:
        self._on_device(lambda d: self.sp.next_track(device_id=d))

    def previous(self) -> None:
        self._on_device(lambda d: self.sp.previous_track(device_id=d))

    def play_context(self, uri: str) -> None:
        self._on_device(lambda d: self.sp.start_playback(device_id=d, context_uri=uri))

    def set_shuffle(self, state: bool) -> None:
        self.sp.shuffle(state)

    def set_repeat(self, state: str) -> None:
        self.sp.repeat(state)

    def set_volume(self, percent: int) -> None:
        self.sp.volume(percent)

    # Spotify's February 2026 API change replaced /me/tracks and /playlists/{id}/tracks with
    # /me/library and /playlists/{id}/items. The new endpoints are tried first; the old ones are
    # only a fallback while they still exist. Which one works is remembered.
    _OLD_API_STATUS = (400, 403, 404, 405, 410)

    def _new_or_old(self, key: str, new: Callable[[], object], old: Callable[[], object]):
        if self._use_old.get(key):
            return old()
        try:
            return new()
        except SpotifyException as e:
            if e.http_status not in self._OLD_API_STATUS:
                raise
            log.info("New %s endpoint failed (%s); using the old one", key, e.http_status)
            result = old()
            self._use_old[key] = True
            return result

    def is_liked(self, track_id: str) -> bool:
        uri = f"spotify:track:{track_id}"
        return bool(self._new_or_old(
            "library",
            lambda: self.sp._get("me/library/contains", uris=uri)[0],
            lambda: self.sp.current_user_saved_tracks_contains([track_id])[0]))

    def like(self, track_id: str) -> bool:
        """Save to Liked Songs. Returns False if it was already there."""
        if self.is_liked(track_id):
            return False
        uri = f"spotify:track:{track_id}"
        self._new_or_old("library", lambda: self.sp._put("me/library", uris=uri),
                         lambda: self.sp.current_user_saved_tracks_add([track_id]))
        return True

    def unlike(self, track_id: str) -> None:
        uri = f"spotify:track:{track_id}"
        self._new_or_old("library", lambda: self.sp._delete("me/library", uris=uri),
                         lambda: self.sp.current_user_saved_tracks_delete([track_id]))

    def add_to_playlist(self, playlist_id: str, uri: str) -> None:
        self._new_or_old("playlist",
                         lambda: self.sp._post(f"playlists/{playlist_id}/items", payload={"uris": [uri]}),
                         lambda: self.sp.playlist_add_items(playlist_id, [uri]))
