package io.github.sudovinter.videodownloader

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.net.ServerSocket
import java.nio.file.Files
import javax.crypto.Cipher
import javax.crypto.spec.IvParameterSpec
import javax.crypto.spec.SecretKeySpec
import kotlin.concurrent.thread

class LogicTest {
    private val files = mutableMapOf<String, ByteArray>()
    private var busy = 0

    /** A tiny web server with Range support, so no network is needed. */
    private fun serve(block: (base: String) -> Unit) = ServerSocket(0).use { server ->
        thread(isDaemon = true) {
            while (!server.isClosed) {
                val socket = runCatching { server.accept() }.getOrNull() ?: break
                thread {
                    socket.use { s ->
                        val reader = s.getInputStream().bufferedReader()
                        val path = reader.readLine().split(' ')[1]
                        val headers = generateSequence { reader.readLine() }.takeWhile { it.isNotEmpty() }.toList()
                        val range = headers.firstOrNull { it.startsWith("Range:") }?.substringAfter("bytes=")
                        val out = s.getOutputStream()
                        fun send(status: String, body: ByteArray) {
                            out.write("HTTP/1.1 $status\r\nContent-Length: ${body.size}\r\nRetry-After: 0\r\nConnection: close\r\n\r\n".toByteArray())
                            out.write(body)
                        }
                        val body = files[path]
                        when {
                            body == null -> send("404 Not Found", ByteArray(0))
                            path == "/busy" && busy++ < 2 -> send("429 Too Many Requests", ByteArray(0))
                            range != null -> {
                                val from = range.substringBefore('-').toInt()
                                val to = range.substringAfter('-').toIntOrNull() ?: (body.size - 1)
                                send("206 Partial Content", body.copyOfRange(from, to + 1))
                            }
                            else -> send("200 OK", body)
                        }
                    }
                }
            }
        }
        block("http://127.0.0.1:${server.localPort}")
    }

    private fun temp(): File = Files.createTempDirectory("vd").toFile()

    @Test
    fun directDownloadResumesAndRetries() = serve { base ->
        val data = ByteArray(300_000) { (it % 251).toByte() }
        files["/v.mp4"] = data
        files["/busy"] = data
        val dir = temp()
        val half = File(dir, "a").apply { writeBytes(data.copyOf(1000)) }
        Engine(emptyMap()).file("$base/v.mp4", half)
        assertArrayEquals(data, half.readBytes())
        Engine(emptyMap(), retryDelay = { 0 }).file("$base/busy", File(dir, "b"))
        assertArrayEquals(data, File(dir, "b").readBytes())
        assertThrows(Engine.HttpError::class.java) { Engine(emptyMap()).file("$base/none", File(dir, "c")) }
        assertThrows(Engine.Stopped::class.java) { Engine(emptyMap(), stopped = { true }).file("$base/v.mp4", File(dir, "d")) }
    }

    @Test
    fun bigFilesUseThreeConnections() = serve { base ->
        val data = ByteArray(100_000) { (it % 13).toByte() }
        files["/big.mp4"] = data
        val target = File(temp(), "t")
        File(target.path + ".1").writeBytes(data.copyOfRange(33_333, 40_000))  // left over from before a pause
        Engine(emptyMap()).parallel("$base/big.mp4", target, minimum = 1000)
        assertArrayEquals(data, target.readBytes())
    }

    @Test
    fun hlsIsDecryptedAndJoined() = serve { base ->
        val key = ByteArray(16) { 7 }
        val plain = List(4) { i -> ByteArray(2000) { (i + it).toByte() } }
        plain.forEachIndexed { i, bytes ->
            val iv = ByteArray(16).apply { this[15] = (5 + i).toByte() }
            val cipher = Cipher.getInstance("AES/CBC/PKCS5Padding")
            cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), IvParameterSpec(iv))
            files["/s$i.ts"] = cipher.doFinal(bytes)
        }
        files["/k"] = key
        files["/p.m3u8"] = ("#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:5\n#EXT-X-KEY:METHOD=AES-128,URI=\"k\"\n" +
            (0..3).joinToString("") { "#EXTINF:1,\ns$it.ts\n" }).toByteArray()
        val dir = temp()
        Engine(emptyMap()).hls("$base/p.m3u8", File(dir, "work"), File(dir, "out.ts"))
        assertArrayEquals(plain.reduce { a, b -> a + b }, File(dir, "out.ts").readBytes())
    }

    @Test
    fun playlists() {
        val master = Hls.master("#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID=\"a\",URI=\"a.m3u8\"\n" +
            "#EXT-X-MEDIA:TYPE=SUBTITLES,LANGUAGE=\"hr\",URI=\"hr.m3u8\"\n" +
            "#EXT-X-STREAM-INF:BANDWIDTH=1,RESOLUTION=640x360,CODECS=\"a,b\",AUDIO=\"a\"\nlow.m3u8\n" +
            "#EXT-X-STREAM-INF:BANDWIDTH=9,RESOLUTION=1920x1080\nhigh.m3u8\n", "https://x.test/v/m.m3u8")
        assertEquals(listOf(1080, 360), master.variants.map { it.height })
        assertEquals("https://x.test/v/a.m3u8", master.variants[1].audio)
        assertEquals("hr" to "https://x.test/v/hr.m3u8", master.subtitles.single())
        assertThrows(Hls.Protected::class.java) {
            Hls.segments("#EXT-X-KEY:METHOD=SAMPLE-AES,URI=\"skd://x\"\na.ts\n", "https://x.test/")
        }
        val vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n"
        assertEquals(1, Regex("-->").findAll(Hls.mergeVtt(listOf(vtt, vtt))).count())
    }

    @Test
    fun namesAndAds() {
        val url = "https://www.somesite.tv/watch/1?ep=3"
        assertEquals("My Show - Episode 03", Names.clean("Watch My Show · SomeSite", url))
        assertEquals("My Show Episode 3", Names.clean("My Show Episode 3 English Sub Online Free | SomeSite.tv", url))
        assertEquals(null, Names.episode("https://x.tv/keep/2024"))
        val ads = AdBlock(sequenceOf("popads.net  # comment", ""))
        assertTrue(ads.blocks("https://a.popads.net/x"))
        assertFalse(ads.blocks("https://notpopads.net/"))
        assertEquals("example.co.uk", AdBlock.site("https://www.example.co.uk/a"))
    }

    @Test
    fun sharedFilesMatchTheDesktopApp() {
        val root = File("../..")
        assertEquals(File(root, "videodownloader/data/blocklist.txt").readText(), File("src/main/assets/blocklist.txt").readText())
        val hook = File(root, "videodownloader/browser.py").readText().substringAfter("HOOK = r\"\"\"").substringBefore("\"\"\"")
        assertEquals(hook.trim(), File("src/main/assets/hook.js").readText().trim())
    }

    @Test
    fun updatesCompareVersionsAndCheckFiles() {
        assert(Updater.newer("1.10.0", "1.9.9") && Updater.newer("2.0", "1.9.9") && !Updater.newer("1.0.0", "1.0.0"))
        val file = java.io.File.createTempFile("pkg", ".apk").apply { writeBytes(byteArrayOf(1, 2, 3)) }
        val sum = java.security.MessageDigest.getInstance("SHA-256").digest(byteArrayOf(1, 2, 3)).joinToString("") { "%02x".format(it) }
        assert(Updater.checksumOk(file, "$sum  Video-Downloader.apk\n", "Video-Downloader.apk"))
        assert(!Updater.checksumOk(file, "${"0".repeat(64)}  Video-Downloader.apk\n", "Video-Downloader.apk"))
        assert(!Updater.checksumOk(file, "$sum  other.apk\n", "Video-Downloader.apk"))
    }
}
