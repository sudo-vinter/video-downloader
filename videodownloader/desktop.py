"""Add or remove the app's entry in the desktop's application menu."""
import os, shutil, subprocess
from pathlib import Path

from .resources import ICON

NAME = "video-downloader"


def _data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def entry_path():
    return _data_home() / "applications" / f"{NAME}.desktop"


def installed():
    return entry_path().is_file()


def _quote(path):
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'


def _refresh():
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(entry_path().parent)], capture_output=True)


def install(program):
    """`program` is the AppImage to launch."""
    icon = _data_home() / "icons/hicolor/scalable/apps" / f"{NAME}.svg"
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ICON, icon)
    entry_path().parent.mkdir(parents=True, exist_ok=True)
    entry_path().write_text(
        "[Desktop Entry]\nType=Application\nName=Video Downloader\n"
        "Comment=Find, download and watch videos\n"
        f"Exec={_quote(program)}\nIcon={NAME}\nTerminal=false\n"
        f"Categories=AudioVideo;Video;\nStartupWMClass={NAME}\n", encoding="utf-8")
    _refresh()


def uninstall():
    entry_path().unlink(missing_ok=True)
    (_data_home() / "icons/hicolor/scalable/apps" / f"{NAME}.svg").unlink(missing_ok=True)
    _refresh()
