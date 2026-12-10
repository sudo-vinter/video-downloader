package io.github.sudovinter.videodownloader

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Toast
import android.window.OnBackInvokedCallback
import android.window.OnBackInvokedDispatcher

class MainActivity : Activity(), Browser.Host {
    private lateinit var browser: Browser
    private lateinit var root: FrameLayout
    private lateinit var main: LinearLayout
    private lateinit var address: EditText
    private lateinit var downloadButton: android.widget.TextView
    private lateinit var browserPage: LinearLayout
    private lateinit var listPage: ScrollView
    private lateinit var list: LinearLayout
    private lateinit var settingsPage: LinearLayout
    private lateinit var tabs: List<android.widget.TextView>
    private val handler = Handler(Looper.getMainLooper())
    private val prefs by lazy { getSharedPreferences("settings", MODE_PRIVATE) }
    private var full: View? = null
    private var shown = ""
    private val refresh = object : Runnable {
        override fun run() {
            if (listPage.visibility == View.VISIBLE) drawList()
            handler.postDelayed(this, 1000)
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        Store.load(this)
        browser = Browser(this, this)
        browser.blocking = prefs.getBoolean("block", true)

        address = EditText(this).apply {
            hint = "Search or paste a link"
            setSingleLine()
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_GO
            textSize = 14f
            setTextColor(Ui.text)
            setHintTextColor(Ui.dim)
            background = Ui.rounded(context, Ui.panel)
            setPadding(Ui.dp(context, 12), 0, Ui.dp(context, 12), 0)
            minHeight = Ui.dp(context, 44)
            setSelectAllOnFocus(true)
            setOnEditorActionListener { _, _, _ -> go(text.toString()); true }
        }
        downloadButton = Ui.button(this, "⬇", true) { choose() }
        val bar = Ui.row(this, Ui.weight(address), downloadButton).apply {
            setPadding(Ui.dp(context, 8), Ui.dp(context, 8), Ui.dp(context, 8), Ui.dp(context, 8))
        }
        browserPage = Ui.column(this).apply {
            addView(bar)
            addView(browser.view, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        list = Ui.column(this).apply { setPadding(Ui.dp(context, 12), Ui.dp(context, 4), Ui.dp(context, 12), Ui.dp(context, 12)) }
        listPage = ScrollView(this).apply { addView(list) }
        settingsPage = settings()
        val pages = FrameLayout(this).apply { listOf(browserPage, listPage, settingsPage).forEach { addView(it) } }
        tabs = listOf("Browser", "Downloads", "Settings").mapIndexed { i, name ->
            Ui.label(this, name, 14f).apply {
                gravity = Gravity.CENTER
                minHeight = Ui.dp(context, 52)
                setOnClickListener { show(i) }
            }
        }
        main = Ui.column(this).apply {
            setBackgroundColor(Ui.background)
            addView(pages, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(LinearLayout(context).apply { tabs.forEach { addView(it, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f)) } })
        }
        root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK); addView(main) }
        setContentView(root)
        insets()
        show(0)
        found(0)
        if (!open(intent)) browser.view.loadDataWithBaseURL(null, HOME, "text/html", "utf-8", null)

        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT, OnBackInvokedCallback { back() })
        }
    }

    @Suppress("DEPRECATION")
    private fun insets() {
        window.statusBarColor = Ui.background
        window.navigationBarColor = Ui.background
        if (Build.VERSION.SDK_INT < 35) return
        main.setOnApplyWindowInsetsListener { v, all ->
            val i = all.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
            v.setPadding(i.left, i.top, i.right, i.bottom)
            all
        }
    }

    @Suppress("OVERRIDE_DEPRECATION", "DEPRECATION", "GestureBackNavigation")
    override fun onBackPressed() = back()

    private fun back() {
        when {
            browser.leaveFullscreen() -> {}
            browserPage.visibility != View.VISIBLE -> show(0)
            browser.view.canGoBack() -> browser.view.goBack()
            else -> moveTaskToBack(true)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        open(intent)
    }

    /** A link shared from another app. */
    private fun open(intent: Intent): Boolean {
        val shared = intent.takeIf { it.action == Intent.ACTION_SEND }?.getStringExtra(Intent.EXTRA_TEXT) ?: return false
        val url = Regex("""https?://\S+""").find(shared)?.value ?: return false
        show(0)
        go(url)
        return true
    }

    override fun onResume() {
        super.onResume()
        browser.view.onResume()
        handler.post(refresh)
    }

    override fun onPause() {
        handler.removeCallbacks(refresh)
        browser.view.onPause()
        super.onPause()
    }

    override fun onDestroy() {
        browser.destroy()
        super.onDestroy()
    }

    private fun show(index: Int) {
        listOf(browserPage, listPage, settingsPage).forEachIndexed { i, v -> v.visibility = if (i == index) View.VISIBLE else View.GONE }
        tabs.forEachIndexed { i, t -> t.setTextColor(if (i == index) Ui.accent else Ui.dim) }
        shown = ""
        if (index == 1) drawList()
    }

    private fun go(input: String) {
        val value = input.trim()
        if (value.isEmpty()) return
        val url = when {
            value.startsWith("http://") || value.startsWith("https://") -> value
            "." in value && " " !in value -> "https://$value"
            else -> "https://duckduckgo.com/?q=" + Uri.encode(value)
        }
        getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(address.windowToken, 0)
        address.clearFocus()
        val path = Uri.parse(url).path.orEmpty().lowercase()
        val kind = if (path.endsWith(".m3u8")) "hls" else if (listOf(".mp4", ".webm", ".mkv").any { path.endsWith(it) }) "file" else ""
        if (kind.isNotEmpty()) pick(Found(url, kind, "", ""), url.substringAfterLast('/').substringBefore('?'))
        else browser.view.loadUrl(url)
    }

    override fun found(count: Int) {
        downloadButton.text = if (count > 0) "⬇ $count" else "⬇"
        downloadButton.alpha = if (count > 0) 1f else 0.4f
    }

    override fun address(url: String) {
        if (!address.hasFocus()) address.setText(if (url.startsWith("http")) url else "")
    }

    override fun blocked(url: String) {
        Toast.makeText(this, "Blocked a pop-up from ${Names.host(url)}", Toast.LENGTH_SHORT).show()
    }

    @Suppress("DEPRECATION")
    override fun fullscreen(view: View?) {
        full?.let { root.removeView(it) }
        full = view
        main.visibility = if (view == null) View.VISIBLE else View.GONE
        view?.let { root.addView(it, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT)) }
        requestedOrientation = if (view == null) ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED else ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        if (Build.VERSION.SDK_INT >= 30) window.insetsController?.let {
            it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            if (view == null) it.show(WindowInsets.Type.systemBars()) else it.hide(WindowInsets.Type.systemBars())
        }
    }

    // ── choosing what to download ──

    private fun dialog() = AlertDialog.Builder(this, android.R.style.Theme_Material_Dialog_Alert)

    private fun choose() {
        val media = browser.media.values.sortedByDescending { it.kind == "hls" }
        if (media.isEmpty()) {
            dialog().setTitle("No video found yet")
                .setMessage("Start playing the video on the page, then press the download button again.")
                .setPositiveButton("OK", null).show()
            return
        }
        val names = media.map {
            val type = if (it.kind == "hls") "Video stream (HLS)" else "File"
            "$type\n${Uri.parse(it.url).lastPathSegment.orEmpty().takeLast(40)} · ${Names.host(it.url)}"
        }
        if (media.size == 1) pick(media[0], browser.title())
        else dialog().setTitle("${media.size} videos found")
            .setItems(names.toTypedArray()) { _, i -> pick(media[i], browser.title()) }.show()
    }

    /** For streams, ask for the quality first. */
    private fun pick(found: Found, title: String) {
        val headers = browser.headers(found.url, found.frame)
        val page = browser.pageUrl().ifEmpty { found.url }
        val subs = browser.subtitles.values.map { it.label.ifEmpty { "sub${browser.subtitles.keys.indexOf(it.url) + 1}" } to it.url }
        if (found.kind != "hls") return confirm(found, found.url, "", subs, headers, page, title)
        Toast.makeText(this, "Reading the stream…", Toast.LENGTH_SHORT).show()
        Thread {
            val result = runCatching {
                val (body, base) = Engine(headers).text(found.url)
                Hls.master(body, base)
            }
            runOnUiThread {
                if (isFinishing) return@runOnUiThread
                val master = result.getOrElse {
                    Toast.makeText(this, it.message ?: "Could not read the stream", Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                val all = (subs + master.subtitles).distinctBy { it.second }
                val variants = master.variants
                if (variants.size < 2) {
                    val v = variants.firstOrNull()
                    confirm(found, v?.url ?: found.url, v?.audio ?: "", all, headers, page, title)
                } else dialog().setTitle("Quality")
                    .setItems(variants.map { if (it.height > 0) "${it.height}p" else "${it.bandwidth / 1000} kbps" }.toTypedArray()) { _, i ->
                        confirm(found, variants[i].url, variants[i].audio, all, headers, page, title)
                    }.show()
            }
        }.start()
    }

    private fun confirm(found: Found, url: String, audio: String, subs: List<Pair<String, String>>,
                        headers: Map<String, String>, page: String, title: String) {
        val name = EditText(this).apply { setText(Names.clean(title, page)); setSingleLine() }
        val withSubs = CheckBox(this).apply {
            text = "Download subtitles (${subs.size})"
            isChecked = prefs.getBoolean("subs", true)
            visibility = if (subs.isEmpty()) View.GONE else View.VISIBLE
        }
        val box = Ui.column(this).apply {
            setPadding(Ui.dp(context, 20), Ui.dp(context, 8), Ui.dp(context, 20), 0)
            addView(name)
            addView(withSubs)
        }
        dialog().setTitle("Download").setView(box).setNegativeButton("Cancel", null)
            .setPositiveButton("Download") { _, _ ->
                val chosen = name.text.toString().trim().ifEmpty { "video" }
                val start = {
                    Store.add(Item(System.currentTimeMillis(), url, found.kind, chosen, page, headers, audio,
                        if (withSubs.isChecked) subs else emptyList()))
                    DownloadService.start(this)
                    Toast.makeText(this, "Added to downloads", Toast.LENGTH_SHORT).show()
                }
                if (Store.duplicate(url, page, chosen) == null) start()
                else dialog().setTitle("Already downloaded").setMessage("This video is already in your list. Download it again?")
                    .setNegativeButton("Cancel", null).setPositiveButton("Download again") { _, _ -> start() }.show()
            }.show()
    }

    // ── the list of downloads ──

    private fun size(bytes: Long) = when {
        bytes >= 1L shl 30 -> "%.1f GB".format(bytes / (1L shl 30).toDouble())
        bytes >= 1 shl 20 -> "%.1f MB".format(bytes / (1 shl 20).toDouble())
        else -> "${bytes / 1024} KB"
    }

    private fun drawList() {
        val items = Store.all()
        val state = items.joinToString { "${it.id}${it.status}${it.done}${it.title}" } + "."
        if (state == shown) return
        shown = state
        list.removeAllViews()
        if (items.isEmpty()) list.addView(Ui.label(this, "Nothing here yet. Find a video in the Browser tab.", 15f, Ui.dim),
            Ui.wide(Ui.dp(this, 24)))
        for (item in items) list.addView(card(item), Ui.wide(Ui.dp(this, 8)))
    }

    private fun card(item: Item) = Ui.column(this).apply {
        background = Ui.rounded(context, Ui.panel)
        val pad = Ui.dp(context, 12)
        setPadding(pad, pad, pad, pad)
        addView(Ui.label(context, item.title))
        val info = when (item.status) {
            "done" -> size(item.done) + (if (item.subUris.isEmpty()) "" else " · subtitles") +
                if (item.subs.size > item.subUris.size) " · ${item.subs.size - item.subUris.size} subtitle(s) failed" else ""
            "error" -> item.error
            else -> "${item.status.replaceFirstChar { it.uppercase() }} · ${size(item.done)}" +
                if (item.total > 0) " of ${size(item.total)}" else ""
        }
        addView(Ui.label(context, info, 13f, if (item.status == "error") Ui.accent else Ui.dim))
        if (item.status == "running" || item.status == "paused") addView(
            ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal).apply {
                max = 1000
                progress = if (item.total > 0) (item.done * 1000 / item.total).toInt() else 0
            }, Ui.wide())
        val buttons = mutableListOf<View>()
        fun action(name: String, primary: Boolean = false, click: () -> Unit) {
            buttons += Ui.button(context, name, primary) { click(); shown = ""; drawList() }
                .apply { background = Ui.rounded(context, if (primary) Ui.accent else Ui.background) }
        }
        when (item.status) {
            "done" -> action("Play", true) { play(item) }
            "running", "queued" -> action("Pause") { item.status = "paused"; Store.save() }
            else -> action("Resume", true) { item.status = "queued"; Store.save(); DownloadService.start(context) }
        }
        action("Remove") { remove(item) }
        addView(Ui.row(context, *buttons.toTypedArray()), Ui.wide(Ui.dp(context, 8)))
    }

    /** Opens the video in the player the phone already has. */
    private fun play(item: Item) {
        val uri = Uri.parse(item.uri)
        val intent = Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, contentResolver.getType(uri) ?: "video/*")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        runCatching { startActivity(intent) }.onFailure {
            Toast.makeText(this, "No video player found, or the file was removed", Toast.LENGTH_LONG).show()
        }
    }

    private fun remove(item: Item) {
        val done = item.status == "done"
        dialog().setTitle(if (done) "Delete this video?" else "Remove this download?")
            .setMessage(item.title).setNegativeButton("Cancel", null)
            .setPositiveButton(if (done) "Delete" else "Remove") { _, _ ->
                item.status = "paused"
                Files.delete(this, item.uri)
                item.subUris.forEach { Files.delete(this, it) }
                Store.remove(item.id)
                java.io.File(filesDir, "parts/${item.id}").deleteRecursively()
                shown = ""
                drawList()
            }.show()
    }

    private fun settings() = Ui.column(this).apply {
        setPadding(Ui.dp(context, 20), Ui.dp(context, 20), Ui.dp(context, 20), Ui.dp(context, 20))
        fun option(label: String, key: String, changed: (Boolean) -> Unit = {}) {
            addView(CheckBox(context).apply {
                text = label
                setTextColor(Ui.text)
                isChecked = prefs.getBoolean(key, true)
                setOnCheckedChangeListener { _, on -> prefs.edit().putBoolean(key, on).apply(); changed(on) }
            }, Ui.wide(Ui.dp(context, 8)))
        }
        option("Download subtitles if the video has them", "subs")
        option("Block ads and pop-ups", "block") { browser.blocking = it }
        addView(Ui.label(context, "Videos are saved to ${Files.FOLDER}\n\nOnly download videos you have the right to save. " +
            "DRM protected video is not supported.", 13f, Ui.dim), Ui.wide(Ui.dp(context, 20)))
    }

    companion object {
        private const val HOME = """<meta name="viewport" content="width=device-width">
<body style="background:#0f1115;color:#e8eaf0;font:16px sans-serif;text-align:center;padding:60px 24px">
<h2>Video Downloader</h2><p style="color:#8a90a0">Search or paste a link above. Start the video, then press the red button.</p>"""
    }
}
