#!/usr/bin/env bash
# Fetch Qt WebEngine (with H.264/AAC) and mpv from the official Arch Linux archive and unpack
# them into .deps/ . Nothing is installed system-wide. Signatures are checked with pacman-key.
#
# The PyPI builds of PySide6 cannot play H.264/AAC, which most websites use, hence this script.
# Versions follow your installed qt6-base. Override with QT_WEBENGINE_VERSION or PYSIDE_VERSION.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
command -v pacman >/dev/null || { echo "This build script needs an Arch-based distribution."; exit 1; }
pacman -Q qt6-base >/dev/null 2>&1 || { echo "Install qt6-base, qt6-declarative, qt6-multimedia and qt6-svg first."; exit 1; }

QT=$(pacman -Q qt6-base | awk '{print $2}' | sed 's/-.*//')
DEPS=$ROOT/.deps
PKG=$DEPS/pkg
SYS=$DEPS/root
mkdir -p "$PKG"

latest() { pacman -Si "extra/$1" | awk '/^Version/ && !v {v=$3} END {print v}'; }

# releases of <package> <version> in the archive, oldest first
releases() {
  local dir=${1:0:1}
  curl -fsSL "https://archive.archlinux.org/packages/$dir/$1/" | grep -oE 'href="[^"]+-x86_64\.pkg\.tar\.zst"' |
    cut -d'"' -f2 | sed 's/%3A/:/g; s/%2B/+/g' |
    awk -v want="$1-$2" -v tail="-x86_64.pkg.tar.zst" '{
      r = substr($0, 1, length($0) - length(tail))
      if (r == want || (index(r, want "-") == 1 && substr(r, length(want) + 2) ~ /^[0-9.]+$/)) print }' | sort -V
}

fetch() { # <file name> <package>
  local base=https://archive.archlinux.org/packages/${2:0:1}/$2
  [ -f "$PKG/$1" ] || curl -fsSL -o "$PKG/$1" "$base/$1"
  [ -f "$PKG/$1.sig" ] || curl -fsSL -o "$PKG/$1.sig" "$base/$1.sig"
  pacman-key --verify "$PKG/$1.sig" "$PKG/$1" >"$DEPS/verify.log" 2>&1 || { echo "BAD SIGNATURE: $1"; exit 1; }
}

unpack() { # <package> <version>
  local n
  n=$(releases "$1" "$2" | tail -1)
  [ -n "$n" ] || { echo "not found in the archive: $1 $2"; exit 1; }
  fetch "$n" "$1"
  tar -xf "$PKG/$n" -C "$SYS" --exclude='.*'
  echo "ok  $n"
}

write_env() {
  local r=$SYS/usr
  cat > "$DEPS/env.sh" <<E
export LD_LIBRARY_PATH=$r/lib
export PYTHONPATH=$r/lib/python$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')/site-packages
export QTWEBENGINEPROCESS_PATH=$r/lib/qt6/QtWebEngineProcess
export QTWEBENGINE_RESOURCES_PATH=$r/share/qt6/resources
export QTWEBENGINE_LOCALES_PATH=$r/share/qt6/translations/qtwebengine_locales
E
}

# PySide6 must match the way your qt6-base was built: try the newest release first, then older ones.
VERSION=${PYSIDE_VERSION:-}
if [ -n "$VERSION" ]; then candidates=("$VERSION"); else
  mapfile -t candidates < <(releases pyside6 "$QT" | tac | sed 's/^pyside6-//; s/-x86_64.*//')
fi
for pyside in "${candidates[@]}"; do
  rm -rf "$SYS"; mkdir -p "$SYS"
  unpack qt6-webengine "${QT_WEBENGINE_VERSION:-$(latest qt6-webengine | sed 's/-.*//')}"
  for p in qt6-positioning qt6-webchannel; do unpack "$p" "$QT"; done
  unpack pyside6 "$pyside"
  unpack shiboken6 "$pyside"
  for p in mpv libcdio libcdio-paranoia libsixel libxpresent mujs uchardet; do unpack "$p" "$(latest "$p")"; done
  write_env
  if (. "$DEPS/env.sh" && python3 -c 'from PySide6 import QtWidgets, QtWebEngineWidgets, QtSvg') 2>"$DEPS/import.log"; then
    # libmpv links libmujs by absolute path; point it at the unpacked copy
    "$ROOT/.venv/bin/patchelf" --replace-needed /usr/lib/libmujs.so libmujs.so "$SYS"/usr/lib/libmpv.so.*.*
    echo "System libraries are ready in .deps/"
    exit 0
  fi
  echo "PySide6 $pyside does not match this Qt, trying an older one"
done
echo "No matching PySide6 found, see .deps/import.log"; rm -f "$DEPS/env.sh"; exit 1
