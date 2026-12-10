package io.github.sudovinter.videodownloader

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import java.io.File
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

/** Keeps downloads running while the app is in the background. */
class DownloadService : Service() {
    private val pool = Executors.newFixedThreadPool(2)
    private val active = ConcurrentHashMap.newKeySet<Long>()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        Store.load(this)
        startForeground(1, notification("Downloading…"), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        Store.all().reversed().filter { it.status == "queued" && active.add(it.id) }.forEach { item ->
            pool.execute {
                try {
                    run(item)
                } finally {
                    active.remove(item.id)
                    // resumed while it was still stopping
                    if (Store.get(item.id)?.status == "queued") start(this)
                    else if (active.isEmpty()) stopSelf()
                }
            }
        }
        if (active.isEmpty()) stopSelf()
        return START_NOT_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) {  // Android limits long running downloads
        Store.all().filter { it.status == "running" || it.status == "queued" }.forEach { it.status = "paused"; YtDlp.stop(it) }
        Store.save()
        stopSelf()
    }

    private fun run(item: Item) {
        if (item.status != "queued") return
        item.status = "running"
        item.error = ""
        var saved = 0L
        val engine = Engine(item.headers, stopped = { item.status != "running" }, progress = { done, total ->
            item.done = done
            item.total = total
            val now = System.currentTimeMillis()
            if (now - saved > 1000) {
                saved = now
                Store.save()
                getSystemService(NotificationManager::class.java)
                    .notify(1, notification(item.title, if (total > 0) (done * 100 / total).toInt() else -1))
            }
        })
        val work = File(filesDir, "parts/${item.id}")
        fun report(percent: Int) {
            val now = System.currentTimeMillis()
            if (now - saved > 1000) {
                saved = now
                Store.save()
                getSystemService(NotificationManager::class.java).notify(1, notification(item.title, percent))
            }
        }
        try {
            work.mkdirs()
            if (item.kind == "page") page(item, work, ::report)
            else try {
                direct(item, engine, work)
            } catch (e: Engine.HttpError) {
                // some servers only accept what looks like a browser: yt-dlp often gets through
                if (e.code !in listOf(401, 403, 410)) throw e
                try {
                    // separate audio is only known to the page, not to the video playlist
                    page(item, work, ::report, if (item.audio.isEmpty()) item.url else item.page)
                } catch (second: Exception) {
                    if (item.status != "running") throw Engine.Stopped()
                    throw Exception("${e.message} (yt-dlp: ${YtDlp.reason(second.message)})")
                }
            }
            item.status = "done"
            work.deleteRecursively()
        } catch (e: Engine.Stopped) {
            // paused or removed; the parts stay for later
            if (Store.get(item.id) == null) work.deleteRecursively()
        } catch (e: Exception) {
            if (item.status == "running") {
                item.status = "error"
                item.error = if (item.kind == "page") YtDlp.reason(e.message) else e.message ?: e.javaClass.simpleName
            }
        }
        Store.save()
    }

    private fun page(item: Item, work: File, report: (Int) -> Unit, url: String = item.url) {
        val prefs = getSharedPreferences("settings", MODE_PRIVATE)
        val auto = if (prefs.getBoolean("auto_subs", false)) prefs.getString("sub_langs", "en, hr")!! else ""
        val (video, subs) = YtDlp.download(this, item, File(work, "page").apply { mkdirs() },
            prefs.getBoolean("subs", true), auto, url) { percent ->
            item.total = 1000
            item.done = (percent * 10).toLong()
            report(percent.toInt())
        }
        if (item.status != "running") throw Engine.Stopped()
        val size = video.length()
        val base = publish(item, video, video.extension.lowercase())
        item.subUris = subs.mapNotNull { sub ->
            val tag = sub.name.removePrefix("video.").substringBeforeLast('.')
            runCatching { publishSub(sub, "$base.$tag.${sub.extension}") }.getOrNull()
        }
        // subtitles the browser saw, if yt-dlp found none
        if (item.subUris.isEmpty()) item.subUris = pageSubtitles(item, Engine(item.headers), work, base)
        item.done = size
        item.total = size
    }

    private fun pageSubtitles(item: Item, engine: Engine, work: File, base: String) =
        item.subs.mapIndexedNotNull { i, (language, url) ->
            runCatching {
                val (text, type) = engine.subtitle(url)
                val temp = File(work, "sub$i").apply { writeText(text) }
                publishSub(temp, "$base.${Names.safe(language).take(20)}.$type")
            }.getOrNull()
        }

    private fun direct(item: Item, engine: Engine, work: File) {
        var ext = "mp4"
        var video = File(work, "video")
        if (item.kind == "hls") {
            engine.hls(item.url, File(work, "v"), video)
            val inputs = mutableListOf(video)
            if (item.audio.isNotEmpty()) inputs += File(work, "audio").also { engine.hls(item.audio, File(work, "a"), it) }
            val mp4 = File(work, "out.mp4")
            if (Remux.toMp4(inputs, mp4)) video = mp4
            else if (inputs.size > 1) error("Could not join video and audio")
            else ext = "ts"  // still playable
        } else {
            engine.parallel(item.url, video)
            ext = Regex("""\.(mp4|webm|mkv|mov|m4v|mp3|m4a|ogg)(\?|$)""", RegexOption.IGNORE_CASE)
                .find(item.url)?.groupValues?.get(1)?.lowercase() ?: "mp4"
        }
        if (item.status != "running") throw Engine.Stopped()
        val size = video.length()
        val base = publish(item, video, ext)
        // a missing subtitle is not an error
        item.subUris = pageSubtitles(item, engine, work, base)
        item.done = size
        item.total = size
    }

    /** Puts the video into Download/ and returns the name it got, without extension. */
    private fun publish(item: Item, video: File, ext: String): String {
        val uri = Files.publish(this, video, "${Names.safe(item.title)}.$ext", Files.mime(ext))
        item.uri = uri.toString()
        // subtitles take the video's final name, so players find them
        return (Files.name(this, uri) ?: Names.safe(item.title)).substringBeforeLast('.')
    }

    private fun publishSub(file: File, name: String) =
        Files.publish(this, file, name, Files.mime(name.substringAfterLast('.'))).toString()

    private fun notification(text: String, percent: Int = -1): Notification {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel("downloads", "Downloads", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, "downloads")
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle(text)
            .setContentIntent(open)
            .setOnlyAlertOnce(true)
            .apply { if (percent >= 0) setProgress(100, percent, false) }
            .build()
    }

    companion object {
        fun start(context: Context) {
            context.startForegroundService(Intent(context, DownloadService::class.java))
        }
    }
}
