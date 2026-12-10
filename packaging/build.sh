#!/usr/bin/env bash
# Build dist/Video-Downloader-x86_64.AppImage
set -euo pipefail
cd "$(dirname "$0")/.."

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
[ -f .deps/env.sh ] || bash packaging/get-system-libs.sh
. .deps/env.sh
SYS=.deps/root/usr

TOOL=.deps/appimagetool
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi

DENO=$(.venv/bin/python -c 'from deno import find_deno_bin; print(find_deno_bin())')
rm -rf build dist/video-downloader AppDir
.venv/bin/pyinstaller --noconfirm --log-level WARN --windowed --name video-downloader \
  --specpath build --distpath dist --workpath build --paths . \
  --additional-hooks-dir "$PWD/packaging/hooks" \
  --add-data "$PWD/videodownloader/data:videodownloader/data" \
  --add-binary "$PWD/$SYS/lib/libmpv.so.2:." --add-binary "$DENO:." --hidden-import mpv \
  --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-binaries imageio_ffmpeg --collect-data imageio_ffmpeg \
  packaging/entry.py

mkdir -p AppDir/usr/webengine
cp -a dist/video-downloader AppDir/usr/app
# PyInstaller does not know about the unpacked WebEngine: copy its helper process and resources
cp "$SYS/lib/qt6/QtWebEngineProcess" AppDir/usr/webengine/
cp -a "$SYS/share/qt6/resources" AppDir/usr/webengine/resources
cp -a "$SYS/share/qt6/translations/qtwebengine_locales" AppDir/usr/webengine/locales
cp videodownloader/data/icon.svg AppDir/video-downloader.svg
cp videodownloader/data/icon.svg AppDir/.DirIcon
cp packaging/video-downloader.desktop AppDir/
install -m755 packaging/AppRun AppDir/AppRun

mkdir -p dist
OUT=dist/Video-Downloader-x86_64.AppImage
ARCH=x86_64 "$TOOL" --appimage-extract-and-run --no-appstream AppDir "$OUT.new"
mv -f "$OUT.new" "$OUT"   # works even while the old version is running
echo "Built $OUT"
