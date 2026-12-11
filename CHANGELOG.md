# Changelog

## 1.1.0
- All platforms are released together under one version: Windows, Linux (Flatpak, AppImage) and Android.
- The apps check GitHub for a newer version (once a day, can be turned off) and update themselves: the Windows installer is started, the AppImage replaces itself, Android opens its installer, and the Flatpak opens the release page. Downloads are verified against `SHA256SUMS`.
- Windows: first version for Windows 10 and 11: installer and portable zip, with the same features as the Linux version.
- Text files are always read and written as UTF-8, and Windows' reserved file names (`CON`, `NUL` …) are avoided.

- Android: first version of the app: browser, direct, HLS and yt-dlp downloads with subtitles, library,
  MP3 extraction and private folder.

## 1.0.2
- The upscaling feature is now called Video Enhancer.

## 1.0.1
- Flatpak package for distributions the AppImage does not run on.
- Flatpak: fixed black pages and freezes in the built-in browser with the NVIDIA driver.

## 1.0.0
First public version: built-in browser with video detection, direct/HLS/yt-dlp downloads,
subtitles, mpv player with a video enhancer, library, private folder, ad and pop-up blocking.
