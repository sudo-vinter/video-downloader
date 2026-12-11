<div align="center">

<img src="videodownloader/data/icon.svg" width="96" alt="">

# Video Downloader

**Browse to a video, download it, watch it. On Windows, Linux and [Android](android/).**

[![Tests](https://github.com/sudo-vinter/video-downloader/actions/workflows/tests.yml/badge.svg)](https://github.com/sudo-vinter/video-downloader/actions/workflows/tests.yml)
[![License: GPL v3+](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)

### Download

[![Download for Windows](https://img.shields.io/badge/Windows-Installer-0078D4?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader-Setup.exe)
[![Download Flatpak](https://img.shields.io/badge/Linux-Flatpak-4A90D9?style=for-the-badge&logo=flatpak&logoColor=white)](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader.flatpak)
[![Download AppImage](https://img.shields.io/badge/Linux-AppImage-555555?style=for-the-badge&logo=appimage&logoColor=white)](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader-x86_64.AppImage)
[![Download for Android](https://img.shields.io/badge/Android-APK-3DDC84?style=for-the-badge&logo=android&logoColor=white)](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader.apk)

**Windows**: 10 or 11, 64-bit · **Flatpak**: most Linux distributions · **AppImage**: very recent rolling distributions · **APK**: Android 10+

**Code signing:** the Windows installer will be signed by the [SignPath Foundation](https://signpath.org) once this project is approved by them. Until then Windows shows a SmartScreen warning. Every release comes with `SHA256SUMS`, which the apps check before they update themselves.

![The built-in browser with a detected video](docs/screenshots/browser.png)

</div>

## Features

**Find and download**
- Built-in browser that detects videos while pages play them, including in embedded players
- Direct files with 3 connections, pause and resume
- HLS streams with quality choice, merged into one MP4 (AES-128 supported)
- Whole pages through [yt-dlp](https://github.com/yt-dlp/yt-dlp) when no stream is detected
- Waits and retries when a server says "Too Many Requests"
- Subtitles are saved next to the video (VTT, SRT, ASS, HLS and yt-dlp)

**Watch**
- mpv-based player with a built-in video enhancer (GPU upscaling and sharpening)
- Subtitle look: size, color, font, outline, background, position and delay
- Controls that hide themselves, remembered playback position

**Organize**
- Library with thumbnails, favorites, rename and MP3 extraction
- Warning before downloading the same video twice, and tidy file names
- PIN-locked private folder
- Basic ad and pop-up blocking

| Choosing what to download | Player |
|---|---|
| ![Download dialog](docs/screenshots/download.png) | ![Player with subtitle settings](docs/screenshots/player.png) |

| Library | Settings |
|---|---|
| ![Library](docs/screenshots/library.png) | ![Settings](docs/screenshots/settings.png) |

## Installation

### Windows

Download [Video-Downloader-Setup.exe](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader-Setup.exe) and run it. It installs for your user only and needs no administrator rights; a portable [zip](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader-windows.zip) is also available. Windows may show a SmartScreen warning because the installer is not code-signed: choose **More info**, then **Run anyway**.

Every feature of the Linux version is there. One difference: the browser engine that comes with the Windows build cannot play H.264/AAC video itself, so a video may not play inside the built-in browser. It is still found and downloaded, and the built-in player plays it.

### Android

Download [Video-Downloader.apk](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader.apk) on the phone and open it.
Android asks once to allow installing apps from your browser. See the [Android README](android/README.md) for what differs from the desktop app.

### Linux

Two packages are published with every [desktop release](https://github.com/sudo-vinter/video-downloader/releases/latest):

| Package | Runs on | Size |
|---|---|---|
| **[Flatpak](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader.flatpak)** (recommended) | Ubuntu, Fedora, Debian, Mint, Arch and most others | about 250 MB, plus the KDE runtime |
| **[AppImage](https://github.com/sudo-vinter/video-downloader/releases/latest/download/Video-Downloader-x86_64.AppImage)** | very recent rolling distributions only | about 410 MB, nothing to install |

#### Flatpak

[Set up Flatpak with Flathub](https://flathub.org/setup) if you have not already, then:

```sh
flatpak install --user Video-Downloader.flatpak
flatpak run io.github.sudo_vinter.VideoDownloader
```

It also appears in your application menu. The sandbox can write to your Videos folder only, so keep the download folder inside it. Settings and library live in `~/.var/app/io.github.sudo_vinter.VideoDownloader`.

To uninstall: `flatpak uninstall --user io.github.sudo_vinter.VideoDownloader`

#### AppImage

```sh
chmod +x Video-Downloader-x86_64.AppImage
./Video-Downloader-x86_64.AppImage
```

To add it to your application menu, open **Settings → Application menu**.

It is built from an up-to-date CachyOS (Arch-based) system, so it needs:

- glibc **2.44 or newer** (Arch, CachyOS, EndeavourOS and similar)
- a CPU with **x86-64-v3** (AVX2, roughly Intel Haswell / AMD Excavator or newer)

The video enhancer needs OpenGL 4.6 with either package.

## Usage

1. Open a website in the **Browser** tab and start the video.
2. Press **Download** when it lights up, then pick the quality, name and subtitles.
3. Find it in **Library**.

| Key in the player | Action |
|---|---|
| Space | Play or pause |
| Left / Right, mouse wheel | Seek |
| F | Full screen |
| M | Mute |
| V | Show or hide subtitles |
| H | Hide controls |

## Building from source

Windows: `python packaging/windows/build.py` on Windows with Python 3.13 and 7-Zip (and Inno Setup for the installer).

The AppImage build needs an Arch-based distribution, because the PyPI builds of PySide6 cannot play H.264/AAC. The script takes the codec-enabled Qt WebEngine and mpv from the official Arch archive, checks their signatures and unpacks them into `.deps/`. Nothing is installed system-wide.

```sh
sudo pacman -S --needed python qt6-base qt6-declarative qt6-multimedia qt6-svg
git clone https://github.com/sudo-vinter/video-downloader.git
cd video-downloader
./packaging/build.sh      # result: dist/Video-Downloader-x86_64.AppImage
./run.sh                  # or run from source
```

The Flatpak builds on any distribution with `flatpak` installed:

```sh
./packaging/build-flatpak.sh   # installs it and writes dist/Video-Downloader.flatpak
```

## Project layout

| Path | Contents |
|---|---|
| `videodownloader/core.py` | Database, download queue, HLS, subtitles, yt-dlp (no GUI) |
| `videodownloader/browser.py` | Embedded browser, media detection, pop-up handling |
| `videodownloader/player.py` | mpv player, video enhancer, subtitle settings |
| `videodownloader/window.py` | Main window |
| `packaging/` | AppImage, Flatpak and Windows build scripts |
| `android/` | The Android app ([its README](android/README.md)) |
| `tests/` | Tests; none of them touch the internet |

## Data and privacy

The app has no telemetry and no account. The only connection it makes on its own is a check for a newer version on GitHub, at most once a day (it can be turned off in Settings). Settings, history and the download list live in `~/.local/share/video-downloader` (`%LOCALAPPDATA%\video-downloader` on Windows, inside the app's private folder on Android). The PIN only locks the private folder inside the app; **files are not encrypted**.

To block more hosts, add them one per line to `~/.local/share/video-downloader/blocklist.txt`.

## Limitations and legal

- DRM-protected video (Widevine, SAMPLE-AES) is **not** supported and will not be.
- Subtitles that are part of the picture cannot be extracted.
- Websites change; detection can fail on some of them.

> [!CAUTION]
> Download only videos you own, that are freely licensed, or that you have permission to save. Respect copyright and the terms of the websites you use. The authors are not responsible for misuse.

## Contributing

Bug reports and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GPL-3.0-or-later](LICENSE). Bundled components keep their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
