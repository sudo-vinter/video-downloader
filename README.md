<div align="center">

<img src="videodownloader/data/icon.svg" width="96" alt="">

# Video Downloader

**Browse to a video, download it, watch it, all in one Linux app.**

[![Tests](https://github.com/sudo-vinter/video-downloader/actions/workflows/tests.yml/badge.svg)](https://github.com/sudo-vinter/video-downloader/actions/workflows/tests.yml)
[![License: GPL v3+](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)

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
- mpv-based player with [Anime4K](https://github.com/bloc97/Anime4K) upscaling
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

| Your system | Use |
|---|---|
| Ubuntu, Fedora, Debian, Mint and most others | [Flatpak](#flatpak) |
| Arch, CachyOS and other very recent rolling distributions | Flatpak or [AppImage](#appimage) |

### Flatpak

Download `Video-Downloader.flatpak` from [Releases](https://github.com/sudo-vinter/video-downloader/releases), then:

```sh
flatpak install --user Video-Downloader.flatpak
flatpak run io.github.sudo_vinter.VideoDownloader
```

It also appears in your application menu. The KDE runtime it needs is fetched from Flathub, so [Flatpak with Flathub](https://flathub.org/setup) has to be set up. The sandbox can write to your Videos folder only; keep the download folder inside it. Its settings and library live in `~/.var/app/io.github.sudo_vinter.VideoDownloader`.

### AppImage

Download `Video-Downloader-x86_64.AppImage` from [Releases](https://github.com/sudo-vinter/video-downloader/releases), then:

```sh
chmod +x Video-Downloader-x86_64.AppImage
./Video-Downloader-x86_64.AppImage
```

To get it into your application menu, open **Settings → Application menu**.

The AppImage is built from an up-to-date CachyOS (Arch-based) system, so it is **not portable to every distribution**:

- glibc **2.44 or newer** (rolling distributions such as Arch, CachyOS or EndeavourOS)
- a CPU with the **x86-64-v3** instruction set (AVX2, roughly Intel Haswell / AMD Excavator or newer)
- OpenGL 4.6 for Anime4K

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
| `videodownloader/player.py` | mpv player, Anime4K, subtitle settings |
| `videodownloader/window.py` | Main window |
| `packaging/` | AppImage and Flatpak build scripts |
| `tests/` | Tests; none of them touch the internet |

## Data and privacy

The app has no telemetry and no account. Settings, history and the download list live in `~/.local/share/video-downloader`. The PIN only locks the private folder inside the app; **files are not encrypted**.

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
