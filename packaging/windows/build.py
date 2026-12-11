"""Build the Windows app: dist/Video-Downloader-Setup.exe and dist/Video-Downloader-windows.zip.

Run on Windows with Python 3.13 and 7-Zip: python packaging/windows/build.py
The installer is only made when Inno Setup is present."""
import hashlib, os, shutil, subprocess, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK, DIST = ROOT / "build" / "windows", ROOT / "dist"
NAME = "Video Downloader"
# libmpv, built by https://github.com/shinchiro/mpv-winbuild-cmake. Old releases are removed there:
# if the download fails, update both lines.
MPV_URL = ("https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/20261210/"
           "mpv-dev-x86_64-20261210-git-afd386480c.7z")
MPV_SHA256 = "9f7cb0c52e4e1297aa5ab2e33fe59273b81646a8d93b9361042d8d4c875d3af5"


def tool(name, *places):
    for place in (shutil.which(name), *places):
        if place and Path(place).is_file():
            return str(place)
    return None


def libmpv():
    archive = WORK / MPV_URL.rsplit("/", 1)[1]
    if not archive.is_file():
        WORK.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(MPV_URL, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != MPV_SHA256:
        archive.unlink()
        sys.exit("libmpv: checksum mismatch")
    seven = tool("7z", r"C:\Program Files\7-Zip\7z.exe")
    if not seven:
        sys.exit("7-Zip is needed to unpack libmpv")
    subprocess.run([seven, "e", "-y", f"-o{WORK}", str(archive), "libmpv-2.dll"], check=True, stdout=subprocess.DEVNULL)
    return WORK / "libmpv-2.dll"


def main():
    from deno import find_deno_bin
    data = ROOT / "videodownloader" / "data"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--windowed",
                    "--name", NAME, "--icon", str(data / "icon.ico"), "--specpath", str(WORK),
                    "--distpath", str(DIST), "--workpath", str(WORK), "--paths", str(ROOT),
                    "--add-data", f"{data}{os.pathsep}videodownloader/data",
                    "--add-binary", f"{libmpv()}{os.pathsep}.", "--add-binary", f"{find_deno_bin()}{os.pathsep}.",
                    "--hidden-import", "mpv", "--collect-all", "yt_dlp", "--collect-all", "yt_dlp_ejs",
                    "--collect-binaries", "imageio_ffmpeg", "--collect-data", "imageio_ffmpeg",
                    str(ROOT / "packaging" / "entry.py")], check=True)
    app = DIST / NAME
    # developer tools, QML and the 50 translations of the browser engine are never used
    qt = app / "_internal" / "PySide6"
    for path in (*qt.glob("resources/*devtools*"), qt / "qml"):
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    for path in (qt / "translations" / "qtwebengine_locales").glob("*.pak"):
        if path.name != "en-US.pak":
            path.unlink()
    for name in ("LICENSE", "THIRD_PARTY.md"):
        shutil.copy(ROOT / name, app)
    shutil.make_archive(str(DIST / "Video-Downloader-windows"), "zip", DIST, NAME)
    iscc = tool("iscc", r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe")
    if not iscc:
        print("Inno Setup not found: installer skipped")
        return
    sys.path.insert(0, str(ROOT))
    from videodownloader import __version__
    subprocess.run([iscc, "/Q", f"/DVersion={__version__}", f"/DSource={app}", f"/O{DIST}",
                    str(ROOT / "packaging" / "windows" / "installer.iss")], check=True)


if __name__ == "__main__":
    main()
