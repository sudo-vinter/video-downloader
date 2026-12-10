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
        Store.all().filter { it.status == "running" || it.status == "queued" }.forEach { it.status = "paused" }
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
        try {
            work.mkdirs()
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
                engine.file(item.url, video)
                ext = Regex("""\.(mp4|webm|mkv|mov|m4v|mp3|m4a|ogg)(\?|$)""", RegexOption.IGNORE_CASE)
                    .find(item.url)?.groupValues?.get(1)?.lowercase() ?: "mp4"
            }
            val mime = when (ext) {
                "webm" -> "video/webm"; "mkv" -> "video/x-matroska"; "mov" -> "video/quicktime"; "ts" -> "video/mp2t"
                "mp3" -> "audio/mpeg"; "m4a" -> "audio/mp4"; "ogg" -> "audio/ogg"; else -> "video/mp4"
            }
            if (item.status != "running") throw Engine.Stopped()
            val uri = Files.publish(this, video, "${Names.safe(item.title)}.$ext", mime)
            item.uri = uri.toString()
            // subtitles take the video's final name, so players find them; a missing one is not an error
            val base = (Files.name(this, uri) ?: Names.safe(item.title)).substringBeforeLast('.')
            item.subUris = item.subs.mapIndexedNotNull { i, (language, url) ->
                runCatching {
                    val (text, type) = engine.subtitle(url)
                    val temp = File(work, "sub$i").apply { writeText(text) }
                    val tag = Names.safe(language).take(20)
                    val subMime = if (type == "vtt") "text/vtt" else if (type == "srt") "application/x-subrip" else "text/x-ssa"
                    Files.publish(this, temp, "$base.$tag.$type", subMime).toString()
                }.getOrNull()
            }
            item.status = "done"
            work.deleteRecursively()
        } catch (e: Engine.Stopped) {
            // paused or removed; the parts stay for later
            if (Store.get(item.id) == null) work.deleteRecursively()
        } catch (e: Exception) {
            if (item.status == "running") {
                item.status = "error"
                item.error = e.message ?: e.javaClass.simpleName
            }
        }
        Store.save()
    }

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
