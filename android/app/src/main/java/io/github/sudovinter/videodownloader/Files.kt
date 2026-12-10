package io.github.sudovinter.videodownloader

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.provider.MediaStore
import java.io.File

/** Finished files go to Download/Video Downloader, where every player and file manager sees them. */
object Files {
    const val FOLDER = "Download/Video Downloader/"

    fun mime(ext: String) = when (ext.lowercase()) {
        "webm" -> "video/webm"; "mkv" -> "video/x-matroska"; "mov" -> "video/quicktime"; "ts" -> "video/mp2t"
        "mp3" -> "audio/mpeg"; "m4a" -> "audio/mp4"; "ogg", "opus" -> "audio/ogg"
        "vtt" -> "text/vtt"; "srt" -> "application/x-subrip"; "ass", "ttml" -> "text/x-ssa"
        else -> "video/mp4"
    }

    fun rename(context: Context, uri: String, name: String) {
        context.contentResolver.update(Uri.parse(uri),
            ContentValues().apply { put(MediaStore.MediaColumns.DISPLAY_NAME, name) }, null, null)
    }

    /** Copies out of Download/ into [target] and removes the original. */
    fun take(context: Context, uri: String, target: File) {
        context.contentResolver.openInputStream(Uri.parse(uri))!!.use { input -> target.outputStream().use { input.copyTo(it) } }
        delete(context, uri)
    }

    fun publish(context: Context, source: File, name: String, mime: String): Uri {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, name)
            put(MediaStore.MediaColumns.MIME_TYPE, mime)
            put(MediaStore.MediaColumns.RELATIVE_PATH, FOLDER)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: error("Could not create the file")
        resolver.openOutputStream(uri)!!.use { out -> source.inputStream().use { it.copyTo(out) } }
        resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
        source.delete()
        return uri
    }

    fun name(context: Context, uri: Uri): String? = runCatching {
        context.contentResolver.query(uri, arrayOf(MediaStore.MediaColumns.DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null }
    }.getOrNull()

    fun delete(context: Context, uri: String) {
        if (uri.isNotEmpty()) runCatching { context.contentResolver.delete(Uri.parse(uri), null, null) }
    }
}
