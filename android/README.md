# Video Downloader for Android

The same downloading features as the desktop app. There is no built-in player: **Play** opens the video in the
player you already use, so the desktop player's video enhancer and subtitle styling are not part of this version.

- Browser with tabs, bookmarks, history and ad/pop-up blocking that finds videos as pages play them
- Direct files (three connections, pause and resume) and HLS streams with quality choice, saved as MP4
- Whole pages (YouTube and many other sites) through yt-dlp, also used when a server refuses the direct download
- Subtitles saved next to the video, optionally auto-generated captions; add your own subtitle file
- Library with thumbnails, search, sorting, favorites, rename, share and MP3 extraction
- PIN-locked private folder
- Files go to `Download/Video Downloader/`; yt-dlp can be updated from Settings

Android 10 or newer, arm64 (x86_64 for emulators). DRM protected video is not supported.

## Build

JDK 17 and the Android SDK (platform 36) are required.

```sh
cd android
./gradlew testDebugUnitTest assembleDebug     # app/build/outputs/apk/debug/
```

A signed release build reads the key from the environment (`VD_KEYSTORE`, `VD_KEYSTORE_PASSWORD`, key alias
`video-downloader`): `./gradlew assembleRelease`. Never commit the key.

`assets/hook.js` and `assets/blocklist.txt` are copies of the desktop app's detection script and block list;
a unit test fails if they drift apart.
