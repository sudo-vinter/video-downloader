"""What only Windows needs before the interface starts."""
import ctypes, os, subprocess, sys

from . import core


def prepare():
    # a windowed program has no console: keep messages in a log file instead of crashing on print
    if sys.stdout is None or sys.stderr is None:
        core.DATA.mkdir(parents=True, exist_ok=True)
        log = open(core.DATA / "app.log", "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    # ffmpeg and deno, also the ones yt-dlp starts, must not flash console windows
    start = subprocess.Popen.__init__

    def quiet(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        start(self, *args, **kwargs)

    subprocess.Popen.__init__ = quiet
    # own taskbar icon and grouping
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("sudo-vinter.VideoDownloader")
