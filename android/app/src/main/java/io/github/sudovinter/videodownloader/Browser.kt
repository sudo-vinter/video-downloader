package io.github.sudovinter.videodownloader

import android.annotation.SuppressLint
import android.content.Context
import android.net.Uri
import android.os.Message
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONArray
import java.io.ByteArrayInputStream

data class Found(val url: String, val kind: String, val frame: String, val label: String,
                 val sent: Map<String, String> = emptyMap())  // headers the page used, when seen

/** A WebView that notes the videos and subtitles its pages load, and stops ads and pop-ups. */
@SuppressLint("SetJavaScriptEnabled")
class Browser(context: Context, private val host: Host) {
    interface Host {
        fun found(browser: Browser)
        fun address(browser: Browser, url: String)
        fun visited(url: String, title: String)
        fun blocked(url: String)
        fun fullscreen(view: View?)
    }

    val view = WebView(context)
    val media = LinkedHashMap<String, Found>()
    val subtitles = LinkedHashMap<String, Found>()
    var blocking = true
    private val ads = AdBlock(context.assets.open("blocklist.txt").bufferedReader().readLines().asSequence())
    private val hook = context.assets.open("hook.js").bufferedReader().readText()
    private var page = ""
    private var custom: WebChromeClient.CustomViewCallback? = null
    private val segment = Regex("""\.(ts|m4s|aac|key)(\?|$)""", RegexOption.IGNORE_CASE)

    init {
        view.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            setSupportMultipleWindows(true)
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            allowFileAccess = false
            allowContentAccess = false
            // sites serve their normal mobile pages to Chrome, not to "wv"
            userAgentString = userAgentString.replace("; wv", "").replace(Regex("""Version/\S+ """), "")
        }
        CookieManager.getInstance().setAcceptThirdPartyCookies(view, true)
        if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT))
            WebViewCompat.addDocumentStartJavaScript(view, hook, setOf("*"))
        view.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(v: WebView, request: WebResourceRequest): WebResourceResponse? {
                val url = request.url.toString()
                if (blocking && !request.isForMainFrame && ads.blocks(url))
                    return WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))
                val sent = request.requestHeaders.toMap()
                v.post { sniff(url, sent["Referer"] ?: page, sent) }
                return null
            }

            override fun shouldOverrideUrlLoading(v: WebView, request: WebResourceRequest): Boolean {
                val url = request.url.toString()
                if (!url.startsWith("http")) return true
                // redirects to ad networks, or to another site without a tap
                val sneaky = request.isForMainFrame && !request.hasGesture() && !request.isRedirect &&
                    page.startsWith("http") && AdBlock.site(url) != AdBlock.site(page)
                if (blocking && request.isForMainFrame && (ads.blocks(url) || sneaky)) {
                    host.blocked(url)
                    return true
                }
                return false
            }

            override fun doUpdateVisitedHistory(v: WebView, url: String, isReload: Boolean) {
                if (url != page || isReload) {
                    page = url
                    media.clear()
                    subtitles.clear()
                    host.found(this@Browser)
                    host.address(this@Browser, url)
                }
            }
        }
        view.webChromeClient = object : WebChromeClient() {
            override fun onReceivedTitle(v: WebView, title: String) = host.visited(page, title)

            override fun onConsoleMessage(message: ConsoleMessage): Boolean {
                val text = message.message()
                if (!text.startsWith("__vd__")) return false
                runCatching {
                    val a = JSONArray(text.removePrefix("__vd__"))
                    add(Found(a.getString(0), a.getString(1), a.getString(2), a.optString(3)))
                }
                return true
            }

            // links that open a new tab load here if they stay on the site; other pop-ups are dropped
            override fun onCreateWindow(v: WebView, isDialog: Boolean, isUserGesture: Boolean, result: Message): Boolean {
                if (blocking && !isUserGesture) return false
                val probe = WebView(v.context)
                probe.webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(w: WebView, request: WebResourceRequest): Boolean {
                        val url = request.url.toString()
                        if (blocking && (ads.blocks(url) || AdBlock.site(url) != AdBlock.site(page))) host.blocked(url)
                        else view.loadUrl(url)
                        w.post { w.destroy() }
                        return true
                    }
                }
                (result.obj as WebView.WebViewTransport).webView = probe
                result.sendToTarget()
                return true
            }

            override fun onShowCustomView(video: View, callback: CustomViewCallback) {
                custom = callback
                host.fullscreen(video)
            }

            override fun onHideCustomView() {
                custom = null
                host.fullscreen(null)
            }
        }
    }

    fun leaveFullscreen(): Boolean {
        val callback = custom ?: return false
        callback.onCustomViewHidden()
        custom = null
        host.fullscreen(null)
        return true
    }

    private fun sniff(url: String, frame: String, sent: Map<String, String>) {
        val path = Uri.parse(url).path?.lowercase() ?: return
        val kind = when {
            path.endsWith(".m3u8") -> "hls"
            listOf(".mp4", ".webm", ".mkv", ".mov", ".m4v", ".mp3", ".m4a").any { path.endsWith(it) } -> "file"
            listOf(".vtt", ".srt", ".ass").any { path.endsWith(it) } -> "sub"
            else -> return
        }
        add(Found(url, kind, frame, "", sent))
    }

    private fun add(found: Found) {
        val url = found.url
        if (found.kind == "sub") {
            if (listOf("thumb", "sprite", "storyboard", "preview").none { it in url.lowercase() } && subtitles.size < 30) {
                if (subtitles[url]?.label.isNullOrEmpty()) subtitles[url] = found
            }
        } else if ((found.kind == "file" || found.kind == "hls") && !segment.containsMatchIn(url) &&
            (url !in media && media.size < 30 || media[url]?.sent?.isEmpty() == true && found.sent.isNotEmpty())) {
            media[url] = found
            host.found(this)
        }
    }

    /** The headers the page itself would send, so the server accepts the download. */
    fun headers(url: String, frame: String, sent: Map<String, String> = emptyMap()): Map<String, String> = buildMap {
        sent.filterKeys { name -> skipped.none { it.equals(name, true) } }.forEach { put(it.key, it.value) }
        put("User-Agent", view.settings.userAgentString)
        val from = sent["Referer"] ?: frame.ifEmpty { page }
        if (from.startsWith("http")) {
            put("Referer", from)
            // video servers often refuse a request without it
            val uri = Uri.parse(from)
            put("Origin", sent["Origin"] ?: "${uri.scheme}://${uri.encodedAuthority}")
        }
        CookieManager.getInstance().getCookie(url)?.let { put("Cookie", it) }
    }

    private val skipped = listOf("Range", "Accept-Encoding", "Origin", "Referer", "Cookie", "User-Agent", "If-Range",
        "If-None-Match", "If-Modified-Since", "X-Requested-With")

    fun title(): String = view.title.orEmpty()
    fun pageUrl(): String = page

    fun destroy() {
        (view.parent as? ViewGroup)?.removeView(view)
        view.destroy()
    }
}
