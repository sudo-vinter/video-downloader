package io.github.sudovinter.videodownloader

import android.app.Activity
import android.app.DownloadManager
import android.content.Intent
import android.graphics.Bitmap
import android.media.ThumbnailUtils
import android.net.Uri
import android.provider.OpenableColumns
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.util.Size
import android.view.View
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Toast
import androidx.core.content.FileProvider
import java.io.File
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec
import kotlin.concurrent.thread

const val PICK_SUBTITLE = 7

fun size(bytes: Long) = when {
    bytes >= 1L shl 30 -> "%.1f GB".format(bytes / (1L shl 30).toDouble())
    bytes >= 1 shl 20 -> "%.1f MB".format(bytes / (1 shl 20).toDouble())
    else -> "${bytes / 1024} KB"
}

/** The download list and library, or with [private] the PIN-locked folder. */
class Library(private val activity: Activity, private val private: Boolean) {
    private val context get() = activity
    private val prefs = activity.getSharedPreferences("settings", Activity.MODE_PRIVATE)
    private val list = Ui.column(activity)
    private val thumbs = HashMap<Long, Bitmap?>()
    private var shown = ""
    private var query = ""
    private var order = 0
    private var favorites = false
    private var unlocked = !private
    private var subtitleFor: Item? = null

    val view: LinearLayout = Ui.column(activity).apply {
        val pad = Ui.dp(context, 12)
        setPadding(pad, Ui.dp(context, 8), pad, 0)
        if (!private) addView(header())
        addView(ScrollView(context).apply { addView(list) }, LinearLayout.LayoutParams(-1, 0, 1f))
    }

    private fun header(): View {
        val search = EditText(context).apply {
            hint = "Search"
            setSingleLine()
            textSize = 14f
            setTextColor(Ui.text)
            setHintTextColor(Ui.dim)
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun afterTextChanged(s: Editable?) { query = s.toString(); draw() }
            })
        }
        lateinit var sort: android.widget.TextView
        sort = Ui.button(context, "Newest") {
            order = (order + 1) % 3
            sort.text = listOf("Newest", "Name", "Size")[order]
            draw()
        }
        lateinit var star: android.widget.TextView
        star = Ui.button(context, "☆") {
            favorites = !favorites
            star.text = if (favorites) "★" else "☆"
            draw()
        }
        val folder = Ui.button(context, "📂") {
            runCatching { activity.startActivity(Intent(DownloadManager.ACTION_VIEW_DOWNLOADS)) }
        }
        return Ui.row(context, Ui.weight(search), sort, star, folder)
    }

    /** Lock the private folder again. */
    fun lock() {
        if (private) unlocked = false
        shown = ""
    }

    fun draw() {
        if (!unlocked) return drawPin()
        var items = Store.all().filter { it.path.isNotEmpty() == private }
        if (!private) {
            items = items.filter { it.title.contains(query, true) && (!favorites || it.favorite) }
            if (order == 1) items = items.sortedBy { it.title.lowercase() }
            if (order == 2) items = items.sortedByDescending { it.done }
            items = items.sortedBy { it.status == "done" }  // unfinished ones stay on top
        }
        val state = items.joinToString { "${it.id}${it.status}${it.done}${it.title}${it.favorite}${thumbs.containsKey(it.id)}" } + "."
        if (state == shown) return
        shown = state
        list.removeAllViews()
        if (items.isEmpty()) list.addView(Ui.label(context, if (private) "Nothing private yet. Move a video here from Downloads."
        else "Nothing here yet. Find a video in the Browser tab.", 15f, Ui.dim), Ui.wide(Ui.dp(context, 24)))
        for (item in items) list.addView(card(item), Ui.wide(Ui.dp(context, 8)))
    }

    private fun redraw() {
        shown = ""
        draw()
    }

    private fun card(item: Item) = Ui.column(context).apply {
        background = Ui.rounded(context, Ui.panel)
        val pad = Ui.dp(context, 12)
        setPadding(pad, pad, pad, pad)
        val info = when {
            item.status == "done" -> size(item.done) +
                (if (item.subUris.isEmpty() && item.subPaths.isEmpty()) "" else " · subtitles") +
                if (item.subs.size > item.subUris.size + item.subPaths.size) " · a subtitle failed" else ""
            item.status == "error" -> item.error
            item.kind == "page" -> "${item.status.replaceFirstChar { it.uppercase() }} · ${item.done / 10}%"
            else -> "${item.status.replaceFirstChar { it.uppercase() }} · ${size(item.done)}" +
                if (item.total > 0) " of ${size(item.total)}" else ""
        }
        val texts = Ui.column(context).apply {
            addView(Ui.label(context, (if (item.favorite) "★ " else "") + item.title))
            addView(Ui.label(context, info, 13f, if (item.status == "error") Ui.accent else Ui.dim))
        }
        if (item.status == "done") {
            val image = ImageView(context).apply {
                scaleType = ImageView.ScaleType.CENTER_CROP
                setBackgroundColor(Ui.background)
                setImageBitmap(thumbnail(item))
                layoutParams = LinearLayout.LayoutParams(Ui.dp(context, 96), Ui.dp(context, 54))
            }
            addView(Ui.row(context, image, Ui.weight(texts)))
        } else addView(texts)
        if (item.status == "running" || item.status == "paused") addView(
            ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal).apply {
                max = 1000
                progress = if (item.total > 0) (item.done * 1000 / item.total).toInt() else 0
            }, Ui.wide())
        val buttons = mutableListOf<View>()
        fun action(name: String, primary: Boolean = false, click: () -> Unit) {
            buttons += Ui.button(context, name, primary) { click(); redraw() }
                .apply { background = Ui.rounded(context, if (primary) Ui.accent else Ui.background) }
        }
        when (item.status) {
            "done" -> {
                action("Play", true) { open(item, Intent.ACTION_VIEW) }
                action("Share") { open(item, Intent.ACTION_SEND) }
                if (private) {
                    action("Restore") { restore(item) }
                    action("Delete") { remove(item) }
                } else action("More…") { more(item) }
            }
            "running", "queued" -> action("Pause") { item.status = "paused"; YtDlp.stop(item); Store.save() }
            else -> action("Resume", true) { item.status = "queued"; Store.save(); DownloadService.start(context) }
        }
        if (item.status != "done") action("Remove") { remove(item) }
        addView(Ui.row(context, *buttons.toTypedArray()), Ui.wide(Ui.dp(context, 8)))
    }

    private fun thumbnail(item: Item): Bitmap? {
        if (thumbs.containsKey(item.id)) return thumbs[item.id]
        thumbs[item.id] = null
        thread {
            val bitmap = runCatching {
                if (item.path.isNotEmpty()) ThumbnailUtils.createVideoThumbnail(File(item.path), Size(320, 180), null)
                else context.contentResolver.loadThumbnail(Uri.parse(item.uri), Size(320, 180), null)
            }.getOrNull()
            activity.runOnUiThread {
                if (bitmap != null) {
                    thumbs[item.id] = bitmap
                    redraw()
                }
            }
        }
        return null
    }

    private fun uri(item: Item): Uri = if (item.path.isEmpty()) Uri.parse(item.uri)
    else FileProvider.getUriForFile(context, "${context.packageName}.files", File(item.path))

    /** Opens the video in the player the phone already has, or shares it. */
    private fun open(item: Item, action: String) {
        runCatching {
            val uri = uri(item)
            val type = context.contentResolver.getType(uri) ?: "video/*"
            val intent = Intent(action).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            if (action == Intent.ACTION_VIEW) intent.setDataAndType(uri, type)
            else intent.setType(type).putExtra(Intent.EXTRA_STREAM, uri)
            activity.startActivity(if (action == Intent.ACTION_VIEW) intent else Intent.createChooser(intent, "Share"))
        }.onFailure { toast("No app can open this, or the file was removed") }
    }

    private fun toast(text: String) = Toast.makeText(context, text, Toast.LENGTH_LONG).show()

    private fun more(item: Item) {
        val actions = listOf(
            (if (item.favorite) "Remove from favorites" else "Add to favorites") to { item.favorite = !item.favorite; Store.save() },
            "Rename" to { rename(item) },
            "Extract MP3" to { mp3(item) },
            "Add subtitle file" to {
                subtitleFor = item
                activity.startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*")
                    .addCategory(Intent.CATEGORY_OPENABLE), PICK_SUBTITLE)
            },
            "Move to private" to { hide(item) },
            "Delete" to { remove(item) },
        )
        dialog(context).setTitle(item.title)
            .setItems(actions.map { it.first }.toTypedArray()) { _, i -> actions[i].second(); redraw() }.show()
    }

    private fun rename(item: Item) {
        val field = EditText(context).apply { setText(item.title); setSingleLine() }
        dialog(context).setTitle("Rename").setView(field).setNegativeButton("Cancel", null)
            .setPositiveButton("Rename") { _, _ ->
                val title = Names.safe(field.text.toString())
                runCatching {
                    val uri = Uri.parse(item.uri)
                    val old = Files.name(context, uri)!!
                    val oldBase = old.substringBeforeLast('.')
                    Files.rename(context, item.uri, "$title.${old.substringAfterLast('.')}")
                    val base = Files.name(context, uri)!!.substringBeforeLast('.')
                    item.subUris.forEach { sub ->
                        Files.name(context, Uri.parse(sub))?.let { Files.rename(context, sub, base + it.removePrefix(oldBase)) }
                    }
                    item.title = title
                    Store.save()
                }.onFailure { toast("Could not rename the file") }
                redraw()
            }.show()
    }

    private fun mp3(item: Item) {
        toast("Extracting audio…")
        thread {
            val out = File(context.cacheDir, "${item.id}.mp3")
            val input = File(context.cacheDir, "${item.id}.input")
            val result = runCatching {
                context.contentResolver.openInputStream(Uri.parse(item.uri))!!.use { i -> input.outputStream().use { i.copyTo(it) } }
                check(YtDlp.ffmpeg(context, "-i", input.path, "-vn", "-q:a", "2", out.path)) { "This video has no sound" }
                val length = out.length()
                val uri = Files.publish(context, out, "${Names.safe(item.title)}.mp3", "audio/mpeg")
                Store.add(Item(System.currentTimeMillis(), item.url, "file", "${item.title} (audio)", item.page, emptyMap(),
                    status = "done", done = length, total = length, uri = uri.toString()))
            }
            input.delete()
            out.delete()
            activity.runOnUiThread { toast(result.exceptionOrNull()?.message ?: "MP3 saved"); redraw() }
        }
    }

    fun addSubtitle(uri: Uri) {
        val item = subtitleFor ?: return
        runCatching {
            val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: error("no name")
            val ext = name.substringAfterLast('.').lowercase()
            require(ext in listOf("vtt", "srt", "ass", "ssa"))
            val temp = File(context.cacheDir, "added.$ext")
            context.contentResolver.openInputStream(uri)!!.use { i -> temp.outputStream().use { i.copyTo(it) } }
            val base = Files.name(context, Uri.parse(item.uri))!!.substringBeforeLast('.')
            item.subUris = item.subUris + Files.publish(context, temp, "$base.$ext", Files.mime(ext)).toString()
            Store.save()
            toast("Subtitle added")
        }.onFailure { toast("Choose a .srt, .vtt or .ass file") }
        redraw()
    }

    private fun remove(item: Item) {
        val done = item.status == "done"
        dialog(context).setTitle(if (done) "Delete this video?" else "Remove this download?")
            .setMessage(item.title).setNegativeButton("Cancel", null)
            .setPositiveButton(if (done) "Delete" else "Remove") { _, _ ->
                item.status = "paused"
                YtDlp.stop(item)
                Files.delete(context, item.uri)
                item.subUris.forEach { Files.delete(context, it) }
                (item.subPaths + item.path).filter { it.isNotEmpty() }.forEach { File(it).delete() }
                Store.remove(item.id)
                File(context.filesDir, "parts/${item.id}").deleteRecursively()
                redraw()
            }.show()
    }

    // ── private folder: files move into the app's own storage, which other apps cannot read ──

    private fun hide(item: Item) {
        if (!prefs.contains("pin")) return toast("Set a PIN in the Private tab first")
        thread {
            val result = runCatching {
                val folder = File(context.filesDir, "private/${item.id}").apply { mkdirs() }
                val subs = item.subUris.mapNotNull { sub ->
                    val name = Files.name(context, Uri.parse(sub)) ?: return@mapNotNull null
                    File(folder, name).also { Files.take(context, sub, it) }.path
                }
                val video = File(folder, Files.name(context, Uri.parse(item.uri))!!)
                Files.take(context, item.uri, video)
                item.path = video.path
                item.subPaths = subs
                item.uri = ""
                item.subUris = emptyList()
                Store.save()
            }
            activity.runOnUiThread { if (result.isFailure) toast("Could not move the file"); redraw() }
        }
    }

    private fun restore(item: Item) {
        thread {
            val result = runCatching {
                val video = File(item.path)
                val uri = Files.publish(context, video, video.name, Files.mime(video.extension))
                item.subUris = item.subPaths.map { File(it) }.filter { it.exists() }
                    .map { Files.publish(context, it, it.name, Files.mime(it.extension)).toString() }
                item.uri = uri.toString()
                item.path = ""
                item.subPaths = emptyList()
                Store.save()
            }
            activity.runOnUiThread { if (result.isFailure) toast("Could not restore the file"); redraw() }
        }
    }

    private fun hash(pin: String, salt: ByteArray) = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
        .generateSecret(PBEKeySpec(pin.toCharArray(), salt, 100_000, 256)).encoded

    private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }
    private fun bytes(hex: String) = hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray()

    private fun drawPin() {
        if (shown == "pin") return
        shown = "pin"
        list.removeAllViews()
        val stored = prefs.getString("pin", null)
        fun field(label: String) = EditText(context).apply {
            hint = label
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            setTextColor(Ui.text)
            setHintTextColor(Ui.dim)
        }
        val first = field(if (stored == null) "Choose a PIN (4 digits or more)" else "PIN")
        val second = field("Repeat the PIN")
        list.addView(first, Ui.wide(Ui.dp(context, 24)))
        if (stored == null) list.addView(second, Ui.wide(Ui.dp(context, 8)))
        list.addView(Ui.button(context, if (stored == null) "Set PIN" else "Unlock", true) {
            val pin = first.text.toString()
            if (stored == null) {
                if (pin.length < 4 || pin != second.text.toString()) return@button toast("Use the same PIN twice, 4 digits or more")
                val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
                prefs.edit().putString("pin", "${hex(salt)}:${hex(hash(pin, salt))}").apply()
            } else {
                val (salt, expected) = stored.split(':')
                if (!MessageDigest.isEqual(hash(pin, bytes(salt)), bytes(expected))) return@button toast("Wrong PIN")
            }
            unlocked = true
            redraw()
        }, Ui.wide(Ui.dp(context, 12)))
        list.addView(Ui.label(context, "The PIN locks this folder inside the app. Files are not encrypted, and uninstalling " +
            "the app deletes them.", 13f, Ui.dim), Ui.wide(Ui.dp(context, 16)))
    }
}
