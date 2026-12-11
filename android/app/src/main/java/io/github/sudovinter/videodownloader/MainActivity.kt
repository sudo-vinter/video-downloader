package io.github.sudovinter.videodownloader

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipboardManager
import android.text.Editable
import android.text.TextWatcher
import android.webkit.CookieManager
import android.webkit.WebStorage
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
    private val pagesOpen = mutableListOf<Browser>()
    private var current = 0
    private val browser get() = pagesOpen[current]
    private lateinit var root: FrameLayout
    private lateinit var main: LinearLayout
    private lateinit var address: EditText
    private lateinit var downloadButton: android.widget.TextView
    private lateinit var tabButton: android.widget.TextView
    private lateinit var holder: FrameLayout
    private lateinit var browserPage: LinearLayout
    private lateinit var copied: LinearLayout
    private lateinit var library: Library
    private lateinit var vault: Library
    private lateinit var settingsPage: View
    private lateinit var sections: List<View>
    private lateinit var tabs: List<android.widget.TextView>
    private val handler = Handler(Looper.getMainLooper())
    private val prefs by lazy { getSharedPreferences("settings", MODE_PRIVATE) }
    private val history by lazy { Marks(prefs, "history", 300) }
    private val bookmarks by lazy { Marks(prefs, "bookmarks", 500) }
    private var full: View? = null
    private var section = 0
    private val refresh = object : Runnable {
        override fun run() {
            if (section == 1) library.draw()
            if (section == 2) vault.draw()
            handler.postDelayed(this, 1000)
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        Store.load(this)
        library = Library(this, false)
        vault = Library(this, true)
        holder = FrameLayout(this)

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
        tabButton = Ui.button(this, "1") { showTabs() }
        val menu = Ui.button(this, "⋮") { menu() }
        val bar = Ui.row(this, Ui.weight(address), tabButton, menu, downloadButton).apply {
            setPadding(Ui.dp(context, 8), Ui.dp(context, 8), Ui.dp(context, 8), Ui.dp(context, 8))
        }
        copied = Ui.column(this)
        browserPage = Ui.column(this).apply {
            addView(bar)
            addView(copied)
            addView(holder, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        }
        settingsPage = ScrollView(this).apply { addView(settings()) }
        sections = listOf(browserPage, library.view, vault.view, settingsPage)
        val pages = FrameLayout(this).apply { sections.forEach { addView(it) } }
        tabs = listOf("Browser", "Downloads", "Private", "Settings").mapIndexed { i, name ->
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
        newTab(null)
        open(intent)
        Thread { runCatching { YtDlp.init(this) } }.start()
        if (prefs.getBoolean("auto_update", true) && System.currentTimeMillis() - prefs.getLong("update_checked", 0) > 86_400_000)
            checkUpdate(false)  // unpacking Python takes a moment the first time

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
            section != 0 -> show(0)
            browser.view.canGoBack() -> browser.view.goBack()
            pagesOpen.size > 1 -> closeTab(current)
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

    override fun onStop() {
        vault.lock()
        super.onStop()
    }

    override fun onDestroy() {
        pagesOpen.forEach { it.destroy() }
        super.onDestroy()
    }

    /** The clipboard can only be read while the window has focus. */
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus || !prefs.getBoolean("clipboard", true)) return
        val text = getSystemService(ClipboardManager::class.java).primaryClip?.getItemAt(0)?.text?.toString() ?: return
        val url = Regex("""https?://\S+""").find(text)?.value ?: return
        if (url == prefs.getString("copied", "") || url == browser.pageUrl()) return
        prefs.edit().putString("copied", url).apply()
        copied.removeAllViews()
        copied.addView(Ui.row(this, Ui.weight(Ui.label(this, "Copied link: ${Names.host(url)}", 13f, Ui.dim)),
            Ui.button(this, "Open", true) { copied.removeAllViews(); go(url) },
            Ui.button(this, "Download") { copied.removeAllViews(); pageDialog(url, "") },
            Ui.button(this, "✕") { copied.removeAllViews() }),
            Ui.wide().apply { setMargins(Ui.dp(this@MainActivity, 8), 0, Ui.dp(this@MainActivity, 8), Ui.dp(this@MainActivity, 8)) })
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(request: Int, result: Int, data: Intent?) {
        super.onActivityResult(request, result, data)
        if (request == PICK_SUBTITLE && result == RESULT_OK) data?.data?.let { library.addSubtitle(it) }
    }

    private fun show(index: Int) {
        if (section == 2 && index != 2) vault.lock()
        section = index
        sections.forEachIndexed { i, v -> v.visibility = if (i == index) View.VISIBLE else View.GONE }
        tabs.forEachIndexed { i, t -> t.setTextColor(if (i == index) Ui.accent else Ui.dim) }
        if (index == 1) library.draw()
        if (index == 2) vault.draw()
    }

    private fun newTab(url: String?) {
        val tab = Browser(this, this)
        tab.blocking = prefs.getBoolean("block", true)
        pagesOpen += tab
        switchTab(pagesOpen.lastIndex)
        if (url == null) home() else tab.view.loadUrl(url)
    }

    private fun switchTab(index: Int) {
        current = index
        holder.removeAllViews()
        holder.addView(browser.view)
        pagesOpen.forEachIndexed { i, b -> if (i == index) b.view.onResume() else b.view.onPause() }
        tabButton.text = pagesOpen.size.toString()
        val url = browser.pageUrl()
        address.setText(if (url.startsWith("http")) url else "")
        found(browser)
    }

    private fun closeTab(index: Int) {
        val gone = pagesOpen.removeAt(index)
        holder.removeAllViews()
        gone.destroy()
        if (pagesOpen.isEmpty()) newTab(null) else switchTab(minOf(if (index < current) current - 1 else current, pagesOpen.lastIndex))
    }

    private fun showTabs() {
        val names = pagesOpen.mapIndexed { i, b -> (if (i == current) "● " else "") + b.title().ifEmpty { "New tab" } }
        dialog().setTitle("Tabs")
            .setItems(names.toTypedArray()) { _, i -> switchTab(i) }
            .setPositiveButton("New tab") { _, _ -> newTab(null) }
            .setNeutralButton("Close this tab") { _, _ -> closeTab(current) }
            .show()
    }

    private fun home() {
        val sites = SITES.joinToString("") { (name, url, color) ->
            """<a href="$url" style="background:$color">$name</a>"""
        }
        browser.view.loadDataWithBaseURL(null, HOME.replace("{sites}", sites), "text/html", "utf-8", null)
    }

    private fun menu() {
        val actions = listOf(
            "Home" to { home() },
            "Reload" to { browser.view.reload() },
            "New tab" to { newTab(null) },
            "Bookmark this page" to {
                bookmarks.add(browser.pageUrl(), browser.title())
                Toast.makeText(this, "Bookmarked", Toast.LENGTH_SHORT).show()
            },
            "Bookmarks" to { showMarks("Bookmarks", bookmarks) },
            "History" to { showMarks("History", history) },
            "Download this page" to { pageDialog(browser.pageUrl(), browser.title()) },
        )
        dialog().setItems(actions.map { it.first }.toTypedArray()) { _, i -> actions[i].second() }.show()
    }

    private fun showMarks(title: String, marks: Marks) {
        val entries = marks.all()
        if (entries.isEmpty()) {
            Toast.makeText(this, "$title: nothing yet", Toast.LENGTH_SHORT).show()
            return
        }
        val names = entries.map { "${it.second.ifEmpty { it.first }}\n${Names.host(it.first)}" }
        val list = dialog().setTitle(title).setItems(names.toTypedArray()) { _, i -> go(entries[i].first) }
            .setNeutralButton("Clear all") { _, _ -> marks.clear() }.create()
        list.show()
        list.listView.setOnItemLongClickListener { _, _, i, _ ->
            marks.remove(entries[i].first)
            list.dismiss()
            showMarks(title, marks)
            true
        }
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
        if (section != 0) show(0)
        if (kind.isNotEmpty()) pick(Found(url, kind, "", ""), url.substringAfterLast('/').substringBefore('?'))
        else browser.view.loadUrl(url)
    }

    override fun found(browser: Browser) {
        if (browser !== this.browser) return
        val count = browser.media.size
        downloadButton.text = if (count > 0) "⬇ $count" else "⬇"
        downloadButton.alpha = if (count > 0 || browser.pageUrl().startsWith("http")) 1f else 0.4f
    }

    override fun address(browser: Browser, url: String) {
        if (browser !== this.browser) return
        copied.removeAllViews()
        if (!address.hasFocus()) address.setText(if (url.startsWith("http")) url else "")
        found(browser)
    }

    override fun visited(url: String, title: String) = history.add(url, title)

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

    private fun dialog() = dialog(this)

    private fun choose() {
        val page = browser.pageUrl()
        val media = browser.media.values.sortedByDescending { it.kind == "hls" }
        // these sites hide their files; yt-dlp knows them
        if (page.startsWith("http") && (media.isEmpty() || AdBlock.site(page) in PAGE_SITES))
            return pageDialog(page, browser.title())
        if (media.isEmpty()) {
            Toast.makeText(this, "Open a page with a video first", Toast.LENGTH_SHORT).show()
            return
        }
        val names = media.map {
            val type = if (it.kind == "hls") "Video stream (HLS)" else "File"
            "$type\n${Uri.parse(it.url).lastPathSegment.orEmpty().takeLast(40)} · ${Names.host(it.url)}"
        } + "Not the right one? Download the whole page (yt-dlp)"
        dialog().setTitle("${media.size} found")
            .setItems(names.toTypedArray()) { _, i ->
                if (i < media.size) pick(media[i], browser.title()) else pageDialog(page, browser.title())
            }.show()
    }

    private fun pageDialog(url: String, title: String) {
        if (!url.startsWith("http")) return
        val labels = listOf("Best quality", "1080p", "720p", "480p", "360p", "Audio only (MP3)")
        val heights = listOf(0, 1080, 720, 480, 360, -1)
        dialog().setTitle("Quality").setItems(labels.toTypedArray()) { _, i ->
            val subs = browser.subtitles.values.mapIndexed { n, s -> s.label.ifEmpty { "sub${n + 1}" } to s.url }
            confirm("page", url, "", if (browser.pageUrl() == url) subs else emptyList(), browser.headers(url, url), url,
                title.ifEmpty { Names.host(url) }, heights[i])
        }.show()
    }

    /** For streams, ask for the quality first. */
    private fun pick(found: Found, title: String) {
        val headers = browser.headers(found.url, found.frame, found.sent)
        val page = browser.pageUrl().ifEmpty { found.url }
        val subs = browser.subtitles.values.map { it.label.ifEmpty { "sub${browser.subtitles.keys.indexOf(it.url) + 1}" } to it.url }
        if (found.kind != "hls") return confirm(found.kind, found.url, "", subs, headers, page, title)
        Toast.makeText(this, "Reading the stream…", Toast.LENGTH_SHORT).show()
        Thread {
            val result = runCatching {
                val (body, base) = Engine(headers).text(found.url)
                Hls.master(body, base)
            }
            runOnUiThread {
                if (isFinishing) return@runOnUiThread
                val master = result.getOrElse {
                    // the server refuses us: let yt-dlp try with the same headers
                    confirm("page", found.url, "", subs, headers, page, title)
                    return@runOnUiThread
                }
                val all = (subs + master.subtitles).distinctBy { it.second }
                val variants = master.variants
                if (variants.size < 2) {
                    val v = variants.firstOrNull()
                    confirm("hls", v?.url ?: found.url, v?.audio ?: "", all, headers, page, title)
                } else dialog().setTitle("Quality")
                    .setItems(variants.map { if (it.height > 0) "${it.height}p" else "${it.bandwidth / 1000} kbps" }.toTypedArray()) { _, i ->
                        confirm("hls", variants[i].url, variants[i].audio, all, headers, page, title)
                    }.show()
            }
        }.start()
    }

    private fun confirm(kind: String, url: String, audio: String, subs: List<Pair<String, String>>,
                        headers: Map<String, String>, page: String, title: String, height: Int = 0) {
        val name = EditText(this).apply { setText(Names.clean(title, page)); setSingleLine() }
        val withSubs = CheckBox(this).apply {
            text = "Download subtitles (${subs.size})"
            isChecked = prefs.getBoolean("subs", true)
            if (kind == "page") text = "Download subtitles if the video has them"
            visibility = if (subs.isEmpty() && kind != "page" || height < 0) View.GONE else View.VISIBLE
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
                    if (kind == "page" && height >= 0) prefs.edit().putBoolean("subs", withSubs.isChecked).apply()
                    Store.add(Item(System.currentTimeMillis(), url, kind, chosen, page, headers, audio,
                        if (withSubs.isChecked && height >= 0) subs else emptyList(), height = height))
                    DownloadService.start(this)
                    Toast.makeText(this, "Added to downloads", Toast.LENGTH_SHORT).show()
                }
                if (Store.duplicate(url, page, chosen) == null) start()
                else dialog().setTitle("Already downloaded").setMessage("This video is already in your list. Download it again?")
                    .setNegativeButton("Cancel", null).setPositiveButton("Download again") { _, _ -> start() }.show()
            }.show()
    }

    private fun checkUpdate(manual: Boolean) {
        Thread {
            val current = packageManager.getPackageInfo(packageName, 0).versionName.orEmpty()
            // test builds can point at a local server; release builds always ask GitHub
            if (applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0)
                prefs.getString("update_api", null)?.let { Updater.api = it }
            val result = runCatching { Updater.check(current) }
            prefs.edit().putLong("update_checked", System.currentTimeMillis()).apply()
            runOnUiThread {
                val release = result.getOrNull()
                when {
                    result.isFailure -> if (manual) Toast.makeText(this, "Could not reach GitHub", Toast.LENGTH_LONG).show()
                    release == null -> if (manual) Toast.makeText(this, "You have the latest version ($current)", Toast.LENGTH_SHORT).show()
                    else -> dialog().setTitle("Version ${release.version} is available")
                        .setMessage("Download and install it now? Your downloads and settings are kept.")
                        .setNegativeButton("Later", null)
                        .setPositiveButton("Update") { _, _ -> installUpdate(release) }.show()
                }
            }
        }.start()
    }

    private fun installUpdate(release: Updater.Release) {
        Toast.makeText(this, "Downloading the update…", Toast.LENGTH_LONG).show()
        Thread {
            val result = runCatching { Updater.download(this, release) {} }
            runOnUiThread {
                result.onSuccess {
                    if (!Updater.install(this, it)) Toast.makeText(this, "Allow installs from this app, then press Update again",
                        Toast.LENGTH_LONG).show()
                }.onFailure { Toast.makeText(this, "Update failed: ${it.message}", Toast.LENGTH_LONG).show() }
            }
        }.start()
    }

    private fun settings() = Ui.column(this).apply {
        val pad = Ui.dp(context, 20)
        setPadding(pad, pad, pad, pad)
        fun option(label: String, key: String, default: Boolean = true, changed: (Boolean) -> Unit = {}) {
            addView(CheckBox(context).apply {
                text = label
                setTextColor(Ui.text)
                isChecked = prefs.getBoolean(key, default)
                setOnCheckedChangeListener { _, on -> prefs.edit().putBoolean(key, on).apply(); changed(on) }
            }, Ui.wide(Ui.dp(context, 8)))
        }
        option("Download subtitles if the video has them", "subs")
        option("Also take auto-generated captions, in these languages:", "auto_subs", false)
        addView(EditText(context).apply {
            setText(prefs.getString("sub_langs", "en, hr"))
            setSingleLine()
            setTextColor(Ui.text)
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun afterTextChanged(s: Editable?) = prefs.edit().putString("sub_langs", s.toString()).apply()
            })
        }, Ui.wide())
        option("Block ads and pop-ups", "block") { on -> pagesOpen.forEach { it.blocking = on } }
        option("Offer to open or download copied links", "clipboard")
        option("Check for updates automatically (contacts GitHub once a day)", "auto_update")
        addView(Ui.button(context, "Check for updates") { checkUpdate(true) }, Ui.wide(Ui.dp(context, 8)))
        addView(Ui.label(context, "Version ${packageManager.getPackageInfo(packageName, 0).versionName}", 13f, Ui.dim))
        addView(Ui.button(context, "Clear browsing data") {
            history.clear()
            CookieManager.getInstance().removeAllCookies(null)
            WebStorage.getInstance().deleteAllData()
            pagesOpen.forEach { it.view.clearCache(true); it.view.clearHistory() }
            Toast.makeText(context, "Cleared", Toast.LENGTH_SHORT).show()
        }, Ui.wide(Ui.dp(context, 16)))
        lateinit var update: android.widget.TextView
        update = Ui.button(context, "Update yt-dlp") {
            update.text = "Updating…"
            Thread {
                val result = runCatching { YtDlp.update(context) }
                runOnUiThread { update.text = result.fold({ "yt-dlp $it" }, { "Update failed, try again" }) }
            }.start()
        }
        addView(update, Ui.wide(Ui.dp(context, 8)))
        addView(Ui.label(context, "If a site stops working, update yt-dlp.\n\nVideos are saved to ${Files.FOLDER}\n\n" +
            "Only download videos you have the right to save. DRM protected video is not supported.", 13f, Ui.dim),
            Ui.wide(Ui.dp(context, 20)))
    }

    companion object {
        private val SITES = listOf(
            Triple("Instagram", "https://www.instagram.com", "#d6307a"), Triple("Facebook", "https://m.facebook.com/watch", "#1877f2"),
            Triple("TikTok", "https://www.tiktok.com", "#17a2a2"), Triple("YouTube", "https://m.youtube.com", "#e62117"),
            Triple("X", "https://x.com", "#3a3f4b"), Triple("Reddit", "https://www.reddit.com", "#ff4500"),
            Triple("Vimeo", "https://vimeo.com/watch", "#1498c4"), Triple("Dailymotion", "https://www.dailymotion.com", "#0066dc"))
        private val PAGE_SITES = setOf("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "twitter.com",
            "x.com", "reddit.com", "vimeo.com", "dailymotion.com")
        private const val HOME = """<meta name="viewport" content="width=device-width">
<style>body{background:#0f1115;color:#e8eaf0;font:16px sans-serif;text-align:center;padding:40px 16px}
a{display:inline-block;width:40%;margin:6px;padding:18px 0;border-radius:12px;color:#fff;text-decoration:none}</style>
<h2>Video Downloader</h2><p style="color:#8a90a0">Search or paste a link above. Start the video, then press the red button.</p>{sites}"""
    }
}

/** The dark dialog used everywhere. */
fun dialog(context: android.content.Context) = AlertDialog.Builder(context, android.R.style.Theme_Material_Dialog_Alert)
