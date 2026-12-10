# Video Downloader for Android

A browser that finds videos as pages play them and downloads them with their subtitles.
There is no built-in player: **Play** opens the video in the player you already use.

- Direct files (resumable) and HLS streams with quality choice, saved as MP4
- Subtitles saved next to the video (VTT, SRT, ASS and HLS subtitle tracks)
- Ad and pop-up blocking, retry when a server says "Too Many Requests"
- Files go to `Download/Video Downloader/`

Android 10 or newer. DRM protected video, DASH streams and the desktop app's yt-dlp fallback are not supported.

## Build

JDK 17 and the Android SDK (platform 36) are required.

```sh
cd android
./gradlew testDebugUnitTest assembleDebug     # app/build/outputs/apk/debug/app-debug.apk
```

A signed release build reads the key from the environment (`VD_KEYSTORE`, `VD_KEYSTORE_PASSWORD`, key alias
`video-downloader`): `./gradlew assembleRelease`. Never commit the key.

`assets/hook.js` and `assets/blocklist.txt` are copies of the desktop app's detection script and block list;
a unit test fails if they drift apart.
