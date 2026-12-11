package io.github.sudovinter.videodownloader

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.net.URL
import java.security.MessageDigest

/** Looks for a newer release on GitHub, downloads it, checks it and hands it to the system installer. */
object Updater {
    var api = "https://api.github.com/repos/sudo-vinter/video-downloader/releases/latest"
    const val NAME = "Video-Downloader.apk"

    class Release(val version: String, val apk: String, val sums: String)

    fun parse(version: String) = Regex("""\d+""").findAll(version).take(3).map { it.value.toInt() }.toList()

    fun newer(candidate: String, current: String): Boolean {
        val a = parse(candidate)
        val b = parse(current)
        for (i in 0 until 3) {
            val x = a.getOrElse(i) { 0 }
            val y = b.getOrElse(i) { 0 }
            if (x != y) return x > y
        }
        return false
    }

    private fun fetch(url: String): ByteArray = URL(url).openConnection().run {
        setRequestProperty("User-Agent", "video-downloader")
        connectTimeout = 20_000
        readTimeout = 30_000
        getInputStream().use { it.readBytes() }
    }

    /** The newest release if it is newer than [current]; null if not. Throws when GitHub cannot be reached. */
    fun check(current: String): Release? {
        val json = JSONObject(String(fetch(api)))
        val version = json.getString("tag_name").trimStart('v')
        if (!newer(version, current)) return null
        val assets = json.getJSONArray("assets")
        val urls = (0 until assets.length()).associate {
            assets.getJSONObject(it).getString("name") to assets.getJSONObject(it).getString("browser_download_url")
        }
        return Release(version, urls[NAME] ?: return null, urls["SHA256SUMS"] ?: return null)
    }

    fun checksumOk(file: File, sums: String, name: String): Boolean {
        val expected = sums.lines().firstNotNullOfOrNull { line ->
            line.split("  ", limit = 2).takeIf { it.size == 2 && it[1].trim().trimStart('*') == name }?.get(0)
        } ?: return false
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(1 shl 16)
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                digest.update(buffer, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) } == expected.trim().lowercase()
    }

    fun download(context: Context, release: Release, progress: (Int) -> Unit): File {
        val folder = File(context.cacheDir, "update").apply { mkdirs() }
        val target = File(folder, NAME)
        val connection = URL(release.apk).openConnection().apply { setRequestProperty("User-Agent", "video-downloader") }
        val total = connection.contentLengthLong
        connection.getInputStream().use { input ->
            target.outputStream().use { output ->
                val buffer = ByteArray(1 shl 16)
                var done = 0L
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    output.write(buffer, 0, n)
                    done += n
                    if (total > 0) progress((done * 100 / total).toInt())
                }
            }
        }
        if (!checksumOk(target, String(fetch(release.sums)), NAME)) {
            target.delete()
            error("The download is damaged (checksum does not match)")
        }
        return target
    }

    /** Opens the system installer. The first time, Android asks the user to allow installs from this app. */
    fun install(context: Context, apk: File): Boolean {
        if (!context.packageManager.canRequestPackageInstalls()) {
            context.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return false
        }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", apk)
        context.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
        return true
    }
}
