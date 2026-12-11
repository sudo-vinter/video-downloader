"""Browser tab: request interception and a script that finds videos in every frame."""
import json
from urllib.parse import urlsplit

from PySide6.QtCore import Signal
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import adblock

MEDIA = (".mp4", ".webm", ".mkv", ".mov", ".m4v", ".mp3", ".m4a", ".ogg", ".flv", ".3gp", ".m3u8", ".mpd")

# Runs in every frame (embedded players too): looks at the response type, not only the extension.
HOOK = r"""
(() => {
  const seen = new Set(), segment = /\.(ts|m4s|aac|key)(\?|$)/i;
  const subFile = /\.(vtt|srt|ass)(\?|$)/i;
  const report = (u, kind, label = '') => {
    try { u = new URL(u, location.href).href } catch (e) { return }
    if (kind !== 'sub' && subFile.test(u)) kind = 'sub';
    if (!u.startsWith('http') || seen.has(u + label) || seen.size > 90) return;
    seen.add(u + label); console.debug('__vd__' + JSON.stringify([u, kind, location.href, label]));
  };
  setInterval(() => document.querySelectorAll('track[src]').forEach(t => {
    if (['subtitles', 'captions', ''].includes(t.getAttribute('kind') || ''))
      report(t.src, 'sub', t.srclang || t.label || '');
  }), 1500);
  const byType = (u, type) => {
    type = (type || '').toLowerCase();
    if (type.includes('text/vtt') || subFile.test(u)) report(u, 'sub');
    else if (type.includes('mpegurl')) report(u, 'hls');
    else if (type.includes('dash+xml')) report(u, 'dash');
    else if (/^(video|audio)\//.test(type) && !/mp2t|iso\.segment/.test(type) && !segment.test(u)) report(u, 'file');
  };
  const byBody = (u, head) => {
    if (head.startsWith('WEBVTT') && !head.includes('#xywh=')) report(u, 'sub');
    else if (head.startsWith('#EXTM3U')) report(u, 'hls');
    else if (head.includes('<MPD')) report(u, 'dash');
  };
  const realFetch = window.fetch;
  if (realFetch) window.fetch = function (...a) {
    return realFetch.apply(this, a).then(r => {
      const type = r.headers.get('content-type') || '', size = +r.headers.get('content-length') || 0;
      byType(r.url, type);
      if (/text|octet|json|^$/.test(type) && size < 2e6 && !segment.test(r.url))
        r.clone().text().then(t => byBody(r.url, t.slice(0, 600))).catch(() => {});
      return r;
    });
  };
  const open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (...a) {
    this.addEventListener('load', () => {
      const u = this.responseURL;
      byType(u, this.getResponseHeader('content-type'));
      if (this.responseType === '' || this.responseType === 'text') byBody(u, this.responseText.slice(0, 600));
      else if (this.responseType === 'arraybuffer' && this.response)
        byBody(u, new TextDecoder().decode(this.response.slice(0, 600)));
    });
    return open.apply(this, a);
  };
  for (const name of ['loadstart', 'play']) document.addEventListener(name, e => {
    const src = e.target.currentSrc || '';
    if (src && !segment.test(src)) report(src, /\.m3u8/i.test(src) ? 'hls' : 'file');
  }, true);
})();
"""

# The WebEngine in the Windows wheels cannot decode H.264/AAC, and players then never ask for their video.
# Claiming support makes them request it, so it can be found and downloaded. YouTube is left alone:
# it has other formats that do play.
CLAIM_CODECS = r"""
(() => {
  const M = window.MediaSource, codec = /avc1|avc3|mp4a/i;
  if (!M || /(^|\.)youtube(-nocookie)?\.com$/.test(location.hostname)
      || M.isTypeSupported('video/mp4; codecs="avc1.64001f"')) return;
  const real = M.isTypeSupported.bind(M), can = HTMLMediaElement.prototype.canPlayType;
  M.isTypeSupported = t => codec.test(t) || real(t);
  HTMLMediaElement.prototype.canPlayType = function (t) { return codec.test(t) ? 'probably' : can.call(this, t) };
})();
"""


class Sniffer(QWebEngineUrlRequestInterceptor):
    """Sees every request (service workers too): reports media, blocks ads."""
    found = Signal(str, str, str)

    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab

    def interceptRequest(self, info):
        url = info.requestUrl().toString()
        main_frame = info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame
        if self.tab.app.blocking and not main_frame and adblock.is_blocked(url):
            info.block(True)
            return
        path = urlsplit(url).path.lower()
        if url.startswith("http") and path.endswith((".vtt", ".srt", ".ass")):
            self.found.emit(url, info.firstPartyUrl().toString(), "sub")
            return
        media = info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMedia
        if url.startswith("http") and (path.endswith(MEDIA) or media and not path.endswith((".ts", ".m4s"))):
            headers = {bytes(k).decode("latin1").lower(): bytes(v).decode("latin1")
                       for k, v in info.httpHeaders().items()}
            kind = "hls" if path.endswith(".m3u8") else "dash" if path.endswith(".mpd") else "file"
            self.found.emit(url, headers.get("referer") or info.firstPartyUrl().toString(), kind)


class Page(QWebEnginePage):
    def __init__(self, profile, tab):
        super().__init__(profile, tab)
        self.tab = tab
        self.newWindowRequested.connect(self.open_window)

    def acceptNavigationRequest(self, url, _type, is_main_frame):
        if is_main_frame and self.tab.app.blocking and adblock.is_blocked(url.toString()):
            self.tab.app.popup_blocked(url.toString())
            return False
        return True

    def open_window(self, request):
        """Pop-ups to other sites are blocked; the user can still open them from the message."""
        url = request.requestedUrl().toString()
        here = self.url().toString()
        if self.tab.app.blocking and (not request.isUserInitiated() or adblock.is_blocked(url)
                                      or here.startswith("http") and not adblock.same_site(url, here)):
            self.tab.app.popup_blocked(url)
            return
        request.openIn(self.tab.app.new_tab(blank=True).page())

    def javaScriptConsoleMessage(self, level, message, line, source):
        if message.startswith("__vd__"):
            try:
                url, kind, frame, name = json.loads(message[6:])
                if kind == "sub":
                    self.tab.add_sub(str(url), str(frame), str(name))
                else:
                    self.tab.add_media(str(url), str(frame), str(kind))
            except (ValueError, TypeError):
                pass


class Tab(QWebEngineView):
    def __init__(self, app):
        super().__init__()
        self.app, self.media, self.subs = app, {}, {}
        self.sniffer = Sniffer(self)
        self.sniffer.found.connect(self.sniffed)
        page = Page(app.profile, self)
        page.setUrlRequestInterceptor(self.sniffer)
        self.setPage(page)
        page.fullScreenRequested.connect(lambda r: r.reject())
        self.urlChanged.connect(self.moved)
        self.titleChanged.connect(lambda t: app.titled(self, t))
        self.loadFinished.connect(self.loaded)
        self.last = ""

    def moved(self, url):
        key = url.toString().split("#")[0]
        if key != self.last:
            self.last = key
            self.media.clear()
            self.subs.clear()
        self.app.refresh_bar()

    def loaded(self, ok):
        url = self.url().toString()
        if ok and url.startswith("http"):
            self.app.visited(url, self.title())

    def sniffed(self, url, referer, kind):
        self.add_sub(url, referer) if kind == "sub" else self.add_media(url, referer, kind)

    def add_sub(self, url, referer, name=""):
        path = urlsplit(url).path.lower()
        # preview-thumbnail tracks look like subtitles
        if not url.startswith("http") or any(w in path for w in ("thumb", "sprite", "storyboard", "preview")):
            return
        old = self.subs.get(url)
        if (not old and len(self.subs) < 40) or (old and name):
            self.subs[url] = (referer or self.url().toString(), name or path.rsplit("/", 1)[-1].rsplit(".", 1)[0])

    def add_media(self, url, referer, kind=""):
        if not url.startswith("http"):
            return
        path = urlsplit(url).path.lower()
        kind = kind or ("hls" if path.endswith(".m3u8") else "dash" if path.endswith(".mpd") else "file")
        old = self.media.get(url)
        if not old and len(self.media) < 60 or old and old[1] == "file" and kind != "file":
            self.media[url] = (referer or self.url().toString(), kind)
            self.app.refresh_bar()

    def scan(self):
        js = """[...document.querySelectorAll('video,audio,source')].map(v=>v.currentSrc||v.src)
          .concat(performance.getEntriesByType('resource').map(e=>e.name)
          .filter(n=>/\\.(mp4|webm|m3u8)(\\?|$)/i.test(n))).filter(s=>s&&s.startsWith('http'))"""
        self.page().runJavaScript(js, 0, lambda found: [self.add_media(u, "") for u in (found or [])[:40]])
