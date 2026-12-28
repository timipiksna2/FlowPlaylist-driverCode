"""Entry point:  python -m melopee [--minimized] [--headless] [--debug]"""

from __future__ import annotations

import os

# numpy's maths library (OpenBLAS) starts a thread per CPU when it's imported and reserves a work
# buffer for each: ~750 MB of memory and 23 threads on a 24-thread CPU. The app only uses numpy for
# a small FFT, which doesn't use that library at all, so one thread is plenty. Must be set before
# numpy is first imported.
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import faulthandler
import logging
import logging.handlers
import socket
import sys
import threading
from pathlib import Path

from . import __version__, brand
from .config import APP_DIR, LOG_PATH, Config, bring_over
from .service import Service

INSTANCE_PORT = 47653  # localhost only; used to make sure only one copy runs

log = logging.getLogger(__name__)


class SingleInstance:
    """The first copy listens on a localhost port. A second copy connects, asks the first
    one to show its window, and exits, so two copies never fight over the keyboard."""

    def __init__(self) -> None:
        self.on_show = None
        self.asked = False  # to show the window before there was one
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
            self._sock.bind(("127.0.0.1", INSTANCE_PORT))
        except OSError:
            self._sock.close()
            self.primary = False
            return
        self.primary = True
        self._sock.listen(2)
        threading.Thread(target=self._serve, name="instance", daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(2)  # a connection that says nothing must not block the next one
                try:
                    if conn.recv(16) == b"show":
                        self.asked = True
                        if self.on_show:
                            self.on_show()
                except OSError:
                    pass

    @staticmethod
    def ask_primary_to_show() -> None:
        try:
            with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=2) as s:
                s.sendall(b"show")
        except OSError:
            pass


def setup_logging(debug: bool) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=2, encoding="utf-8"),
    ]
    if sys.stderr is not None:  # pythonw has no console
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s",
        handlers=handlers,
    )
    for noisy in ("urllib3", "spotipy", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    # Native crashes (e.g. inside ctypes/COM) kill the process before Python can log anything;
    # faulthandler still writes every thread's Python stack to crash.log when that happens.
    global _crash_file
    _crash_file = open(APP_DIR / "crash.log", "a", encoding="utf-8")
    faulthandler.enable(_crash_file, all_threads=True)

    # Errors in background threads would otherwise only go to stderr, which pythonw doesn't have.
    def thread_hook(args):
        logging.getLogger("thread").error("Unhandled error in thread %s", args.thread.name if args.thread else "?",
                                          exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = thread_hook


_crash_file = None


def main() -> None:
    ap = argparse.ArgumentParser(prog="melopee", description=brand.NAME)
    ap.add_argument("--minimized", action="store_true", help="start hidden in the system tray")
    ap.add_argument("--headless", action="store_true", help="run without any window or tray icon")
    ap.add_argument("--debug", action="store_true", help="verbose logging")
    ap.add_argument("--finish-update", nargs=2, metavar=("PID", "FOLDER"), help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.finish_update:  # started by the version before this one, see appupdate.py
        from . import appupdate
        setup_logging(args.debug)
        appupdate.finish(int(args.finish_update[0]), Path(args.finish_update[1]))
        return

    instance = SingleInstance()
    if not instance.primary:
        SingleInstance.ask_primary_to_show()
        return

    try:
        moved = bring_over()
    except OSError as e:
        moved = e
    setup_logging(args.debug)
    if moved:
        log.info("Settings and login from %s: %s", brand.OLD_SLUG, "copied" if moved is True else moved)
    log.info("%s %s starting, config in %s", brand.NAME, __version__, APP_DIR)

    service = Service(Config.load())
    c = service.config
    log.info("Settings: lights %s, knob %s, client id %s",
             f"{c.led_mode}/{c.led_brightness}%" if c.rgb else "green only", c.knob_fw,
             "set" if c.client_id else "missing")
    service.start()
    from . import autostart, launcher
    launcher.ensure()    # our own .exe, so Task Manager shows the app's name, not "Python"
    autostart.bring_over()
    autostart.refresh()  # keeps "Start with Windows" pointing at this copy of the app
    try:
        if args.headless:
            threading.Event().wait()  # until Ctrl+C
        else:
            from .gui import run
            run(service, start_hidden=args.minimized, instance=instance)
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
        log.info("Stopped")


if __name__ == "__main__":
    main()
