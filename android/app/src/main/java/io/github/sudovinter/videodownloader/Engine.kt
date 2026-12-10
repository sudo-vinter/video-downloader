package io.github.sudovinter.videodownloader

import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong
import javax.crypto.Cipher
import javax.crypto.spec.IvParameterSpec
import javax.crypto.spec.SecretKeySpec

/** Downloading without any Android classes, so it can be tested on the computer. */
class Engine(
    private val headers: Map<String, String>,
    private val stopped: () -> Boolean = { false },
    private val progress: (done: Long, total: Long) -> Unit = { _, _ -> },
    private val retryDelay: (attempt: Int) -> Long = { minOf(60_000L, 3_000L shl it) },
) {
    class Stopped : Exception()
    class HttpError(val code: Int) : IOException("The server answered with HTTP $code")

    private fun check() {
        if (stopped()) throw Stopped()
    }

    private fun sleep(millis: Long) {
        val end = System.currentTimeMillis() + millis
        while (System.currentTimeMillis() < end) {
            check()
            Thread.sleep(100)
        }
    }

    /** Opens a link, waiting and retrying when the server says it is busy. */
    fun open(url: String, range: String? = null): HttpURLConnection {
        require(url.startsWith("http://") || url.startsWith("https://")) { "Only web links are supported" }
        var attempt = 0
        while (true) {
            check()
            val c = URL(url).openConnection() as HttpURLConnection
            c.connectTimeout = 30_000
            c.readTimeout = 30_000
            headers.forEach { (k, v) -> c.setRequestProperty(k, v) }
            range?.let { c.setRequestProperty("Range", it) }
            val code = c.responseCode
            if (code in 200..299) return c
            val wait = c.getHeaderField("Retry-After")?.toLongOrNull()?.times(1000)
            c.disconnect()
            if ((code != 429 && code != 503) || attempt >= 6) throw HttpError(code)
            sleep(wait ?: retryDelay(attempt))
            attempt++
        }
    }

    fun text(url: String): Pair<String, String> {
        val c = open(url)
        return c.inputStream.use { it.readBytes().decodeToString() } to c.url.toString()
    }

    /** One file, continuing where an earlier attempt stopped. */
    fun file(url: String, target: File) {
        val have = target.length()
        val c = try {
            open(url, if (have > 0) "bytes=$have-" else null)
        } catch (e: HttpError) {
            if (e.code == 416 && have > 0) return  // already complete
            throw e
        }
        val resumed = c.responseCode == 206
        var done = if (resumed) have else 0L
        val length = c.contentLengthLong
        val total = if (length >= 0) done + length else 0L
        RandomAccessFile(target, "rw").use { out ->
            out.setLength(done)
            out.seek(done)
            c.inputStream.use { input ->
                val buffer = ByteArray(1 shl 16)
                while (true) {
                    check()
                    val n = input.read(buffer)
                    if (n < 0) break
                    out.write(buffer, 0, n)
                    done += n
                    progress(done, total)
                }
            }
        }
        if (total > 0 && done < total) throw IOException("The connection closed early")
    }

    /** A big file over three connections when the server allows ranges, each part resumable. */
    fun parallel(url: String, target: File, minimum: Long = 4L shl 20) {
        val probe = if (target.length() == 0L) open(url, "bytes=0-0") else null
        val size = if (probe?.responseCode == 206)
            probe.getHeaderField("Content-Range")?.substringAfter('/')?.toLongOrNull() ?: 0L else 0L
        probe?.disconnect()
        if (size < minimum) return file(url, target)
        val step = size / 3
        val parts = (0 until 3).map { i -> Triple(File(target.path + ".$i"), i * step, if (i == 2) size - 1 else (i + 1) * step - 1) }
        val total = AtomicLong(parts.sumOf { it.first.length() })
        val pool = Executors.newFixedThreadPool(3)
        try {
            val jobs = parts.map { (part, from, to) -> pool.submit { span(url, part, from, to, total, size) } }
            jobs.forEach {
                try {
                    it.get()
                } catch (e: ExecutionException) {
                    throw e.cause ?: e
                }
            }
        } finally {
            pool.shutdownNow()
        }
        target.outputStream().use { out -> parts.forEach { p -> check(); p.first.inputStream().use { it.copyTo(out) } } }
        parts.forEach { it.first.delete() }
    }

    private fun span(url: String, part: File, from: Long, to: Long, total: AtomicLong, size: Long) {
        val start = from + part.length()
        if (start > to) return
        val c = open(url, "bytes=$start-$to")
        if (c.responseCode != 206) throw IOException("The server stopped accepting ranges")
        java.io.FileOutputStream(part, true).use { out ->
            c.inputStream.use { input ->
                val buffer = ByteArray(1 shl 16)
                while (true) {
                    check()
                    val n = input.read(buffer)
                    if (n < 0) break
                    out.write(buffer, 0, n)
                    progress(total.addAndGet(n.toLong()), size)
                }
            }
        }
        if (part.length() < to - from + 1) throw IOException("The connection closed early")
    }

    /** All segments of a media playlist, three at a time, joined into [target]. */
    fun hls(playlist: String, work: File, target: File) {
        val (body, base) = text(playlist)
        val segments = Hls.segments(body, base)
        if (segments.isEmpty()) throw IOException("The playlist has no segments")
        work.mkdirs()
        val keys = segments.map { it.key }.filter { it.isNotEmpty() }.distinct()
            .associateWith { key -> open(key).inputStream.use { it.readBytes() } }
        val files = segments.indices.map { File(work, "$it.seg") }
        val bytes = AtomicLong(files.sumOf { it.length() })
        val ready = AtomicLong(files.count { it.exists() }.toLong())
        val pool = Executors.newFixedThreadPool(3)
        try {
            val jobs = segments.mapIndexed { i, s ->
                pool.submit {
                    if (files[i].exists()) return@submit
                    val range = s.range?.let { "bytes=${it.first}-${it.first + it.second - 1}" }
                    var data = open(s.url, range).inputStream.use { it.readBytes() }
                    if (s.key.isNotEmpty()) {
                        val cipher = Cipher.getInstance("AES/CBC/PKCS5Padding")
                        cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(keys.getValue(s.key), "AES"), IvParameterSpec(s.iv))
                        data = cipher.doFinal(data)
                    }
                    val part = File(work, "$i.part")
                    part.writeBytes(data)
                    if (!part.renameTo(files[i])) throw IOException("Could not save a segment")
                    val done = bytes.addAndGet(data.size.toLong())
                    // the total is estimated from the finished segments
                    progress(done, done * segments.size / ready.incrementAndGet())
                }
            }
            jobs.forEach {
                try {
                    it.get()
                } catch (e: ExecutionException) {
                    throw e.cause ?: e
                }
            }
        } finally {
            pool.shutdownNow()
        }
        target.outputStream().use { out -> files.forEach { f -> check(); f.inputStream().use { it.copyTo(out) } } }
        work.deleteRecursively()
    }

    /** A subtitle file, or an HLS subtitle playlist, as one text and its extension. */
    fun subtitle(url: String): Pair<String, String> {
        var (body, base) = text(url)
        if (body.trimStart().startsWith("#EXTM3U")) {
            body = Hls.mergeVtt(Hls.segments(body, base).map { text(it.url).first })
        }
        val head = body.trimStart('\uFEFF', ' ', '\n', '\r')
        val ext = when {
            head.startsWith("WEBVTT") -> "vtt"
            head.startsWith("[Script Info]") -> "ass"
            Regex("""^\d+\s*\r?\n\d\d:\d\d:\d\d,""").containsMatchIn(head) -> "srt"
            else -> throw IOException("Not a subtitle file")
        }
        return body to ext
    }
}
