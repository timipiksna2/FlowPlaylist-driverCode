# Changelog

The app is in **alpha**: features are still being added and settings may change between versions.
The keyboard firmware, Pepinot, has its own version (now v0.8.0-alpha). The app shows it in the bottom-right corner.

## 0.31.0-alpha — 2026-12-28

- **Settings** have a place of their own, behind the gear above the tabs: keyboard version (RGB or green lights), knob
  calibration, keyboard software, start with Windows, animated tray icon and updates.
- The first start asks which keyboard you have, with RGB or with green lights.
- Melopee updates itself: *Update to v…* shows at the bottom right when there is a new version. One click downloads it,
  checks it, and starts the app again. If the files can't be replaced, the old version stays. It looks once a day
  (you can switch that off) or when you press *Look for updates*.
- Pressing Like twice to unlike works however fast you press, and at once. The second press counts for 0.6 seconds.
- The signs of the Multifunction and Playlist keys look like those on the keyboard.
- The pin at the top right keeps the window in front of all others.
- *Step by step* in the account card explains how to connect Spotify, with buttons that copy the texts for its form.
  Right-click > Paste works in the Client ID field.
- Says so when the keyboard's original driver (FlowPlaylist) is running as well: then every key is answered twice.
- Many small fixes: a dialog that ended up behind the window, lights that flared up when an effect ended, a knob value sent much later, playlists that didn't load
  after a lost connection, clearer messages when Spotify refuses the login.

## 0.30.0-alpha — 2026-12-28

- *Keyboard software*, above the tabs, updates the keyboard to Pepinot with one click, without a driver and
  as a rule without pressing anything on the board. It always saves what was on the keyboard first.
- That window looks on GitHub for a newer Pepinot, so the keyboard can be updated without a new Melopee. Every
  download is checked before the keyboard is touched. Offline it uses the Pepinot that comes with the app.
- Backups can be put back in the same window, and made at any time.
- Songs in Japanese, Korean, Chinese, Arabic, Greek and other scripts show on the keyboard instead of "????"
  (with Pepinot v0.8.0-alpha: *Keyboard software* installs it). The preview on the Display tab shows them too.
- Easier knob calibration: only fully down and fully up. The app works out the middle, shows what the knob
  reads there, and lets you move it. With the new Pepinot the knob also rests at 50 %, so it is easy to hit.
- The progress bar between the times keeps still: its ends no longer move with the width of the numbers (the
  screen of the keyboard needs the new Pepinot for it).
- Switching between the effects no longer hesitates.
- Pepinot's version is now written as the alpha it is: v7 was v0.7.0-alpha, the new one is v0.8.0-alpha.

## 0.29.0-alpha — 2026-12-28

- Works with the older keyboard that only has green lights: set *Key lights* on the Buttons tab to "Green only".
  Those lights are always on (the keyboard has a switch for them), so the Lights and Effects tabs go away. The
  screen's sleep, clock and night settings are then on the Display tab. Your colours are kept for "RGB".
- The Guide explains every step of making your own Spotify app and connecting it.

## 0.28.0-alpha — first public version

- Keys for Like, Previous, Play/Pause, Next, add to a playlist, and one you choose: play a playlist, shuffle
  or repeat. The knob sets Windows' or Spotify's volume.
- The keyboard's screen shows the song, the artist and where the song is, in five layouts.
- Lights: rainbow, one colour, a colour per key, fireplace, or moving with the music.
- Effects when a key is pressed and when music starts or pauses, with a preview.
- Resting and night hours: dimmer lights or a clock when nothing plays.
- Playback keys keep working through Windows when Spotify can't be reached.
