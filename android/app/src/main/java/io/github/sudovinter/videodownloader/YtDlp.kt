package io.github.sudovinter.videodownloader

import android.content.Context
import com.yausername.ffmpeg.FFmpeg
import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import java.io.File

/** yt-dlp for whole pages (YouTube and hundreds of other sites), and as a fallback. */
object YtDlp {
    private var ready = false

    @Synchronized
    fun init(context: Context) {
        if (ready) return
        YoutubeDL.getInstance().init(context.applicationContext)
        FFmpeg.getInstance().init(context.applicationContext)
        ready = true
    }

    fun update(context: Context): String {
        init(context)
        YoutubeDL.getInstance().updateYoutubeDL(context.applicationContext, YoutubeDL.UpdateChannel.STABLE)
        return YoutubeDL.getInstance().versionName(context) ?: "updated"
    }

    /** Runs the bundled ffmpeg, for MP3 extraction. */
    fun ffmpeg(context: Context, vararg args: String): Boolean {
        init(context)
        val builder = ProcessBuilder(File(context.applicationInfo.nativeLibraryDir, "libffmpeg.so").path,
            "-y", "-loglevel", "error", *args).redirectErrorStream(true)
        val packages = File(context.noBackupFilesDir, "youtubedl-android/packages")
        builder.environment()["LD_LIBRARY_PATH"] =
            "${File(packages, "python/usr/lib").path}:${File(packages, "ffmpeg/usr/lib").path}"
        val process = builder.start()
        process.inputStream.readBytes()
        return process.waitFor() == 0
    }

    fun processId(item: Item) = "download-${item.id}"

    fun stop(item: Item) {
        runCatching { YoutubeDL.getInstance().destroyProcessById(processId(item)) }
    }

    /** Downloads into [work] and returns the video and its subtitle files. */
    fun download(context: Context, item: Item, work: File, withSubs: Boolean, autoLanguages: String,
                 url: String = item.url, progress: (percent: Float) -> Unit): Pair<File, List<File>> {
        init(context)
        fun request(subtitles: Boolean) = YoutubeDLRequest(url).apply {
            val limit = if (item.height > 0) "[height<=?${item.height}]" else ""
            addOption("-o", File(work, "video.%(ext)s").path)
            addOption("-f", if (item.height < 0) "ba/b" else "bv*$limit+ba/b$limit/b")
            if (item.height < 0) {
                addOption("-x")
                addOption("--audio-format", "mp3")
            } else {
                addOption("-S", "res,vcodec:h264,acodec:m4a")  // what every phone player opens
                addOption("--merge-output-format", "mp4")
            }
            addOption("--no-playlist")
            addOption("--no-mtime")
            addOption("--concurrent-fragments", 3)
            addOption("--retries", 10)
            addOption("--fragment-retries", 10)
            addOption("--retry-sleep", "exp=2:60")
            for ((name, value) in item.headers) {
                if (name.equals("User-Agent", true) || name.equals("Referer", true) ||
                    name.equals("Origin", true) || name.equals("Cookie", true)) addOption("--add-header", "$name:$value")
            }
            if (subtitles && item.height >= 0) {
                addOption("--write-subs")
                // auto-generated captions exist in about 100 languages: only take the preferred ones
                val wanted = autoLanguages.split(',').map { it.trim() }.filter { it.isNotEmpty() }
                if (wanted.isEmpty()) addOption("--sub-langs", "all,-live_chat")
                else {
                    addOption("--write-auto-subs")
                    addOption("--sub-langs", wanted.joinToString(",") { "$it.*" })
                }
                addOption("--sub-format", "vtt/srt/best")
            }
        }

        fun run(subtitles: Boolean) {
            YoutubeDL.getInstance().execute(request(subtitles), processId(item)) { percent, _, _ ->
                if (percent >= 0) progress(percent)
            }
        }
        try {
            run(withSubs)
        } catch (e: Exception) {
            // a subtitle must never cost the video
            if (!withSubs || item.status != "running" || e.message?.contains("subtitle", true) != true) throw e
            run(false)
        }
        val files = work.listFiles { f -> f.name.startsWith("video.") }.orEmpty()
        val subs = files.filter { it.extension.lowercase() in listOf("vtt", "srt", "ass", "ttml") }
        val video = files.filter { it !in subs && it.extension != "part" && it.extension != "ytdl" }
            .maxByOrNull { it.length() } ?: error("yt-dlp did not produce a file")
        return video to subs
    }

    /** The one line of yt-dlp's output worth showing. */
    fun reason(message: String?): String =
        message?.lineSequence()?.lastOrNull { it.startsWith("ERROR:") }?.removePrefix("ERROR:")?.trim()
            ?: message?.trim()?.takeLast(200) ?: "yt-dlp failed"
}
