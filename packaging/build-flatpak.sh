#!/usr/bin/env bash
# Build and install the Flatpak for the current user, and write dist/Video-Downloader.flatpak
set -euo pipefail
cd "$(dirname "$0")/.."
APP=io.github.sudo_vinter.VideoDownloader
FLATHUB=https://dl.flathub.org/repo/flathub.flatpakrepo

flatpak remote-add --user --if-not-exists flathub $FLATHUB
flatpak install --user -y --noninteractive flathub org.flatpak.Builder org.kde.Sdk//6.10 org.kde.Platform//6.10 \
  io.qt.PySide.BaseApp//6.10
mkdir -p dist .deps
flatpak run org.flatpak.Builder --user --install --force-clean --state-dir=.deps/flatpak-state \
  --repo=.deps/flatpak-repo .deps/flatpak-build packaging/flatpak/$APP.json
flatpak build-bundle --runtime-repo=$FLATHUB .deps/flatpak-repo dist/Video-Downloader.flatpak $APP
echo "Built dist/Video-Downloader.flatpak"
