"""Paths to bundled files, from source and from the packaged app."""
import sys
from pathlib import Path

_base = Path(sys._MEIPASS) / "videodownloader" if hasattr(sys, "_MEIPASS") else Path(__file__).parent
DATA_DIR = _base / "data"
ICON = DATA_DIR / "icon.svg"
SHADERS = DATA_DIR / "shaders"
FLATPAK = Path("/.flatpak-info").is_file()
