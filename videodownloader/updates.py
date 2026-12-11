"""Look for a newer release on GitHub and install it. No GUI needed."""
import hashlib, json, os, re, subprocess, sys, urllib.request
from pathlib import Path

from . import __version__

API = os.environ.get("VD_UPDATE_API", "https://api.github.com/repos/sudo-vinter/video-downloader/releases/latest")
PAGE = "https://github.com/sudo-vinter/video-downloader/releases/latest"


def parse(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def kind():
    """How this copy was installed: windows, appimage, flatpak, or None when run from source."""
    if sys.platform == "win32":
        return "windows" if getattr(sys, "frozen", False) else None
    if os.environ.get("APPIMAGE"):
        return "appimage"
    return "flatpak" if Path("/.flatpak-info").is_file() else None


ASSETS = {"windows": "Video-Downloader-Setup.exe", "appimage": "Video-Downloader-x86_64.AppImage",
          "flatpak": "Video-Downloader.flatpak"}


def get(url, limit=1 << 20):
    request = urllib.request.Request(url, headers={"User-Agent": "video-downloader", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=20) as r:
        return r.read(limit)


def check(current=__version__):
    """The newest release if it is newer than `current`, else None. Raises on network errors."""
    release = json.loads(get(API))
    version = release["tag_name"].lstrip("v")
    if parse(version) <= parse(current):
        return None
    return {"version": version, "notes": release.get("body") or "",
            "assets": {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}}


def checksum_ok(path, sums, name):
    """`sums` is the text of a SHA256SUMS file."""
    for line in sums.splitlines():
        digest, _, file = line.partition("  ")
        if file.strip().lstrip("*") == name:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            return h.hexdigest() == digest.strip().lower()
    return False


def download(release, folder, progress=lambda done, total: None):
    """Fetches this platform's package into `folder` and checks it against SHA256SUMS. Returns its path."""
    name = ASSETS[kind()]
    url, sums = release["assets"].get(name), release["assets"].get("SHA256SUMS")
    if not url or not sums:
        raise RuntimeError("This release has no package for this system yet")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "video-downloader"})
    with urllib.request.urlopen(request, timeout=30) as r, open(target, "wb") as f:
        total, done = int(r.headers.get("Content-Length") or 0), 0
        for block in iter(lambda: r.read(1 << 20), b""):
            f.write(block)
            done += len(block)
            progress(done, total)
    if not checksum_ok(target, get(sums).decode(errors="replace"), name):
        target.unlink(missing_ok=True)
        raise RuntimeError("The download is damaged (checksum does not match)")
    final = folder / name
    os.replace(target, final)
    return final


def install(package):
    """Returns a message for the user. Windows starts the installer, and the caller must quit the app."""
    how = kind()
    if how == "windows":
        os.startfile(package)  # the installer closes and restarts nothing: the app quits itself
        return "restart"
    if how == "appimage":
        current = Path(os.environ["APPIMAGE"])
        new = current.with_name(current.name + ".new")
        os.replace(package, new)
        os.chmod(new, 0o755)
        os.replace(new, current)  # the running copy keeps working until it is closed
        return "Updated. Close and open the app again to use the new version."
    raise RuntimeError("Cannot install here")
