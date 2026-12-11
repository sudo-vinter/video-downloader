"""The main window: browser, downloads, library, private folder and settings."""
import hashlib, hmac, html, os, shutil, subprocess, threading, time
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineScript
from PySide6.QtWidgets import *

from . import __version__, core, desktop, naming, ui, updates
from .browser import CLAIM_CODECS, HOOK, Tab
from .player import VideoPlayer
from .resources import FLATPAK
from .ui import button, card, label, row, tool
from .widgets import Chooser, DownloadCard, ImageViewer, confirm, size_text

IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".webp")
AUDIO = (".mp3", ".m4a", ".aac", ".ogg")
SITES = [("Instagram", "https://www.instagram.com", "#d6307a"), ("Facebook", "https://m.facebook.com/watch", "#1877f2"),
         ("TikTok", "https://www.tiktok.com", "#17a2a2"), ("YouTube", "https://www.youtube.com", "#e62117"),
         ("X", "https://x.com", "#3a3f4b"), ("Reddit", "https://www.reddit.com", "#ff4500"),
         ("Vimeo", "https://vimeo.com/watch", "#1498c4"), ("Dailymotion", "https://www.dailymotion.com", "#0066dc")]
HOME = "Home"
BROWSER, DOWNLOADS, LIBRARY, PRIVATE, SETTINGS = range(5)


class Signals(QObject):
    thumb = Signal(int)
    converted = Signal(str)
    update_found = Signal(object, bool)   # release (or None), asked by the user
    update_done = Signal(str)


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = core.DB()
        self.manager = core.Manager(self.db)
        self.cookies, self.cards, self.done_ids = {}, {}, None
        self.blocking, self.blocked_url = self.db.get("block_ads", True), ""
        self.thumbing = set()
        self.signals = Signals()
        self.signals.thumb.connect(self.thumb_ready)
        self.signals.converted.connect(self.conversion_done)
        self.signals.update_found.connect(self.update_found)
        self.signals.update_done.connect(self.update_done)
        self.setWindowTitle("Video Downloader")
        self.setAcceptDrops(True)
        self.resize(1200, 780)
        self.setMinimumSize(900, 600)
        self.setup_profile()

        # self.tabs holds the sections; the sidebar switches between them
        self.tabs = QStackedWidget()
        for page in (self.browser_page(), self.downloads_page(), self.library_page(),
                     self.private_page(), self.settings_page()):
            self.tabs.addWidget(page)
        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.sidebar())
        lay.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.tabs.currentChanged.connect(self.section_changed)
        self.toast = ui.Toast(central)
        self.shortcuts()

        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(700)
        self.clip = ""
        QApplication.clipboard().dataChanged.connect(self.clipboard)
        self.new_tab()
        self.tick()
        if updates.kind() and self.db.get("auto_update", True) and not os.environ.get("VD_NO_UPDATE") \
                and time.time() - self.db.get("update_checked", 0) > 86400:
            QTimer.singleShot(8000, lambda: self.check_updates(False))

    def setup_profile(self):
        self.profile = QWebEngineProfile("video-downloader", self)
        self.profile.setPersistentStoragePath(str(core.DATA / "web"))
        self.profile.setCachePath(str(core.DATA / "cache"))
        self.ua = " ".join(p for p in self.profile.httpUserAgent().split() if not p.startswith("QtWebEngine"))
        self.profile.setHttpUserAgent(self.ua)
        hook = QWebEngineScript()
        hook.setName("media-hook")
        hook.setSourceCode(CLAIM_CODECS + HOOK if core.WINDOWS else HOOK)
        hook.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        hook.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        hook.setRunsOnSubFrames(True)
        self.profile.scripts().insert(hook)
        store = self.profile.cookieStore()
        store.cookieAdded.connect(self.cookie_added)
        store.cookieRemoved.connect(lambda c: self.cookies.pop(self.cookie_key(c), None))
        store.loadAllCookies()

    def sidebar(self):
        side = QWidget(objectName="side")
        side.setAttribute(Qt.WA_StyledBackground)
        side.setFixedWidth(206)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(12, 18, 12, 14)
        lay.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(ui.pixmap("download", ui.ACCENT, 24))
        lay.addWidget(row(logo, label("Video Downloader", "h2"), None, spacing=6))
        lay.addSpacing(16)
        self.nav = []
        for i, (glyph, text) in enumerate((("globe", "Browser"), ("download", "Downloads"), ("library", "Library"),
                                           ("lock", "Private"), ("settings", "Settings"))):
            b = QPushButton(ui.icon(glyph), "  " + text, objectName="nav")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setIconSize(QSize(20, 20))
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{text}  (Ctrl+{i + 1})")
            b.clicked.connect(lambda _, n=i: self.tabs.setCurrentIndex(n))
            lay.addWidget(b)
            self.nav.append(b)
        self.nav[0].setChecked(True)
        lay.addStretch()
        self.speed_label = label("", "dim", True)
        lay.addWidget(self.speed_label)
        lay.addWidget(button("Open folder", self.open_folder, glyph="folder"))
        return side

    def shortcuts(self):
        keys = {"Ctrl+T": lambda: (self.tabs.setCurrentIndex(BROWSER), self.new_tab(), self.focus_address()),
                "Ctrl+W": lambda: self.close_tab(self.pages.currentIndex()),
                "Ctrl+L": lambda: (self.tabs.setCurrentIndex(BROWSER), self.focus_address()),
                "Ctrl+D": lambda: self.download_btn.isEnabled() and self.choose(),
                "F5": lambda: self.view().reload(),
                "Alt+Left": lambda: self.view().back(), "Alt+Right": lambda: self.view().forward()}
        for i in range(5):
            keys[f"Ctrl+{i + 1}"] = lambda n=i: self.tabs.setCurrentIndex(n)
        for key, fn in keys.items():
            QShortcut(QKeySequence(key), self, fn)

    def section_changed(self, i):
        self.nav[i].setChecked(True)
        if i != PRIVATE:
            self.lock_vault()

    def dragEnterEvent(self, e):
        if e.mimeData().text().startswith("http"):
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.go(e.mimeData().text().splitlines()[0])

    # ── cookies and headers ───────────────────────────────
    @staticmethod
    def cookie_key(c):
        return (c.domain(), c.path(), bytes(c.name()).decode("latin1"))

    def cookie_added(self, c):
        self.cookies[self.cookie_key(c)] = (bytes(c.value()).decode("latin1"), c.isSecure())

    def headers(self, url, referer=""):
        parts, h = urlsplit(url), {"User-Agent": self.ua}
        if referer.startswith("http"):
            r = urlsplit(referer)
            h["Referer"] = referer
            h["Origin"] = f"{r.scheme}://{r.netloc}"
        host = parts.hostname or ""
        jar = [f"{n}={v}" for (dom, path, n), (v, secure) in self.cookies.items()
               if (host == dom or (dom.startswith(".") and (host.endswith(dom) or host == dom[1:])))
               and (parts.path or "/").startswith(path) and (parts.scheme == "https" or not secure)]
        if jar:
            h["Cookie"] = "; ".join(jar)
        return h

    # ── browser ───────────────────────────────────────────
    def browser_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.address = QLineEdit(placeholderText="Search or paste a video link", clearButtonEnabled=True)
        self.address.addAction(ui.icon("search", ui.DIM), QLineEdit.LeadingPosition)
        self.address.returnPressed.connect(lambda: self.go(self.address.text()))
        nav = lambda name: lambda: getattr(self.view(), name)()
        self.back_btn = tool("back", nav("back"), "Back (Alt+Left)")
        self.fwd_btn = tool("forward", nav("forward"), "Forward (Alt+Right)")
        self.reload_btn = tool("reload", self.reload_or_stop, "Reload (F5)")
        self.star = tool("star", self.toggle_bookmark, "Bookmark this page")
        self.download_btn = button("Download", self.choose, True, "Download the video on this page (Ctrl+D)",
                                   "download")
        self.download_btn.setMinimumWidth(150)
        bar = row(self.back_btn, self.fwd_btn, self.reload_btn, tool("home", self.home, "Home"), self.address,
                  self.star, tool("bookmark", lambda: self.listing("bookmarks"), "Bookmarks"),
                  tool("history", lambda: self.listing("history"), "History"), self.download_btn, spacing=4)
        bar.layout().setContentsMargins(10, 10, 12, 8)
        lay.addWidget(bar)
        self.load_bar = QProgressBar(textVisible=False, objectName="load")
        lay.addWidget(self.load_bar)

        # copied link: offered in a banner, never a popup
        self.banner = QFrame(objectName="banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 6, 8, 6)
        self.banner_text = label("", "dim")
        self.banner_text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bl.addWidget(self.banner_text, 1)
        bl.addWidget(button("Open", lambda: (self.banner.hide(), self.go(self.clip)), True))
        bl.addWidget(button("Download", lambda: (self.banner.hide(), self.download_page(self.clip))))
        bl.addWidget(tool("close", self.banner.hide, "Dismiss", 16))
        self.banner.hide()
        lay.addWidget(self.banner)

        self.pages = QTabWidget(tabsClosable=True, documentMode=True, movable=True, elideMode=Qt.ElideRight)
        self.pages.tabBar().setExpanding(False)
        self.pages.tabBar().setDrawBase(False)
        self.pages.setCornerWidget(tool("plus", lambda: self.new_tab(), "New tab (Ctrl+T)", 18))
        self.pages.tabCloseRequested.connect(self.close_tab)
        self.pages.currentChanged.connect(lambda _: self.refresh_bar())
        lay.addWidget(self.pages, 1)
        return w

    def focus_address(self):
        self.address.setFocus()
        self.address.selectAll()

    def view(self):
        return self.pages.currentWidget()

    def new_tab(self, url="", blank=False):
        tab = Tab(self)
        tab.loading = False
        tab.loadStarted.connect(lambda t=tab: self.loading(t, 5))
        tab.loadProgress.connect(lambda p, t=tab: self.loading(t, p))
        tab.loadFinished.connect(lambda _, t=tab: self.loading(t, 100))
        self.pages.setCurrentIndex(self.pages.addTab(tab, HOME))
        if url:
            tab.load(QUrl(url))
        elif not blank:  # a pop-up we allow loads its own address
            self.home()
        return tab

    def loading(self, tab, percent):
        tab.loading = percent < 100
        if tab is self.view():
            self.load_bar.setValue(percent if tab.loading else 0)
            self.reload_btn.setIcon(ui.icon("close" if tab.loading else "reload"))

    def reload_or_stop(self):
        self.view().stop() if self.view().loading else self.view().reload()

    def close_tab(self, i):
        if self.pages.count() == 1:
            return self.home()
        w = self.pages.widget(i)
        self.pages.removeTab(i)
        w.deleteLater()

    def home(self):
        tiles = "".join(f'<a class="tile" href="{u}"><i style="background:{c}">{n[0]}</i>{n}</a>' for n, u, c in SITES)
        marks = "".join(
            f'<a class="mark" href="{html.escape(r["url"], True)}">{html.escape((r["title"] or r["url"])[:48])}</a>'
            for r in self.db.all("select url,title from bookmarks order by created desc limit 8"))
        if marks:
            marks = f"<h2>Bookmarks</h2><div>{marks}</div>"
        self.view().setHtml(f"""<meta charset=utf-8><title>{HOME}</title><style>
body{{background:{ui.BG};color:{ui.TEXT};font:15px system-ui,sans-serif;margin:0;padding:8vh 20px;text-align:center}}
main{{max-width:660px;margin:auto}} h1{{font-size:32px;margin:0 0 6px}} p{{color:{ui.DIM};margin:0 0 28px}}
input{{width:100%;box-sizing:border-box;background:{ui.CARD};border:1px solid {ui.LINE};border-radius:30px;
color:{ui.TEXT};font-size:16px;padding:15px 24px;outline:none}} input:focus{{border-color:{ui.ACCENT}}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:28px}}
.tile{{background:{ui.CARD};border:1px solid {ui.LINE};border-radius:16px;padding:18px 0 14px;color:{ui.TEXT};
text-decoration:none;transition:.15s}} .tile:hover{{transform:translateY(-3px);border-color:{ui.ACCENT}}}
.tile i{{display:flex;align-items:center;justify-content:center;width:44px;height:44px;border-radius:13px;
margin:0 auto 10px;font:700 20px system-ui;color:#fff}}
h2{{font-size:13px;color:{ui.DIM};text-transform:uppercase;letter-spacing:.08em;margin:34px 0 12px}}
.mark{{display:inline-block;margin:4px;padding:8px 14px;border-radius:20px;background:{ui.CARD};
color:{ui.TEXT};text-decoration:none;border:1px solid {ui.LINE}}}</style>
<main><h1>What do you want to download?</h1><p>Open a page, play the video, then press Download.</p>
<form action="https://duckduckgo.com/" method="get"><input name="q" placeholder="Search the web"></form>
<div class="grid">{tiles}</div>{marks}</main>""")

    def go(self, text):
        text = text.strip()
        if not text:
            return
        if "://" not in text:
            text = "https://" + text if "." in text and " " not in text \
                else "https://duckduckgo.com/?q=" + quote_plus(text)
        self.tabs.setCurrentIndex(BROWSER)
        self.view().load(QUrl(text))
        self.view().setFocus()

    def popup_blocked(self, url):
        self.blocked_url = url
        host = urlsplit(url).hostname or "another page"
        self.toast.show_message(f"Blocked a pop-up from {host}", "Open", self.open_blocked, 5)

    def open_blocked(self):
        url, was = self.blocked_url, self.blocking
        self.blocking = False  # the user asked for this one
        self.new_tab(url)
        QTimer.singleShot(1500, lambda: setattr(self, "blocking", was))

    def visited(self, url, title):
        self.db.run("insert into history(url,title,created) values(?,?,?)", url, title, time.time())

    def titled(self, tab, title):
        i = self.pages.indexOf(tab)
        if i >= 0:
            name = HOME if tab.url().scheme() == "data" or not title else title
            self.pages.setTabText(i, name.replace("&", "&&"))
            self.pages.setTabToolTip(i, name)

    def refresh_bar(self):
        tab = self.view() if hasattr(self, "pages") else None
        if not tab:
            return
        url = tab.url().toString()
        web = url.startswith("http")
        if not self.address.hasFocus():
            self.address.setText(url if web else "")
            self.address.setCursorPosition(0)
        n = len(tab.media)
        self.download_btn.setEnabled(web)
        self.download_btn.setText(f"Download · {n}" if n else "Download")
        self.back_btn.setEnabled(tab.history().canGoBack())
        self.fwd_btn.setEnabled(tab.history().canGoForward())
        if not getattr(tab, "loading", False):
            self.load_bar.setValue(0)
        marked = bool(self.db.one("select 1 from bookmarks where url=?", url))
        self.star.setEnabled(web)
        self.star.setIcon(ui.icon("star", "#ffc857" if marked else ui.TEXT, "#ffc857" if marked else "none"))

    def toggle_bookmark(self):
        url = self.view().url().toString()
        if not url.startswith("http"):
            return
        if self.db.one("select 1 from bookmarks where url=?", url):
            self.db.run("delete from bookmarks where url=?", url)
            self.toast.show_message("Bookmark removed")
        else:
            self.db.run("insert into bookmarks values(?,?,?)", url, self.view().title(), time.time())
            self.toast.show_message("Bookmarked")
        self.refresh_bar()

    def listing(self, table):
        d = QDialog(self)
        name = "Bookmarks" if table == "bookmarks" else "History"
        d.setWindowTitle(name)
        d.resize(680, 540)
        lay, lst, search = QVBoxLayout(d), QListWidget(), QLineEdit(placeholderText=f"Search {name.lower()}")
        lay.setContentsMargins(18, 18, 18, 14)

        def fill():
            lst.clear()
            q = f"%{search.text()}%"
            for r in self.db.all(f"select url,title from {table} where title like ? or url like ? "
                                 "order by created desc limit 300", q, q):
                item = QListWidgetItem(f"{(r['title'] or r['url'])[:80]}\n{r['url'][:90]}")
                item.setData(Qt.UserRole, r["url"])
                lst.addItem(item)

        def delete():
            i = lst.currentItem()
            if i:
                self.db.run(f"delete from {table} where url=?", i.data(Qt.UserRole))
                lst.takeItem(lst.row(i))

        def clear():
            if confirm(d, name, f"Delete all {name.lower()}?"):
                self.db.run(f"delete from {table}")
                fill()

        search.textChanged.connect(fill)
        lst.itemActivated.connect(lambda i: (d.accept(), self.go(i.data(Qt.UserRole))))
        QShortcut(QKeySequence.Delete, lst, delete)
        fill()
        for x in (label(name, "h1"), search, lst, row(button("Remove", delete), button("Clear all", clear), None,
                                                      button("Close", d.reject))):
            lay.addWidget(x)
        d.exec()
        self.refresh_bar()

    def choose(self):
        """Find the qualities of every detected video and ask which one."""
        tab = self.view()
        media = dict(tab.media)
        options = []
        subs = {url: (name, ref) for url, (ref, name) in tab.subs.items()}
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            children = set()
            for url, (ref, kind) in media.items():
                if kind != "hls":
                    continue
                try:
                    text, base = core.fetch_text(url, self.headers(url, ref))
                    variants, protected = core.parse_master(text, base)
                    for name, sub_url in core.parse_subtitles(text, base):
                        subs[sub_url] = (name, ref)
                except Exception:
                    variants, protected = [], False
                if protected:
                    continue
                host = urlsplit(url).netloc
                if variants:
                    for h, bw, vurl, audio in variants:
                        children.update((vurl, audio))
                        quality = f"{h}p" if h else f"{bw // 1000} kbit/s"
                        options.append((quality, f"Stream (HLS) · {host}", url, vurl, "hls", audio, ref))
                else:
                    options.append(("Video stream", f"HLS · {host}", url, url, "hls", "", ref))
            options = [o for o in options if o[2] != o[3] or o[2] not in children]
            for url, (ref, kind) in media.items():
                parts = urlsplit(url)
                name = parts.path.rsplit("/", 1)[-1][-50:] or parts.netloc
                ext = Path(parts.path).suffix[1:].upper()
                if kind == "dash":
                    options.append(("Video stream", f"DASH · {parts.netloc}", url, url, "page", "", ref))
                elif kind == "file":
                    options.append((f"{ext} video" if ext else "Video", f"{name} · {parts.netloc}",
                                    url, url, "file", "", ref))
        finally:
            QApplication.restoreOverrideCursor()
        if not options:
            return self.download_page()
        page = tab.url().toString()
        found = [(url, name, ref) for url, (name, ref) in subs.items()]
        dialog = Chooser(self, naming.clean_title(tab.title(), page), [(o[0], o[1]) for o in options],
                         [f"{name}  ·  {urlsplit(url).path.rsplit('/', 1)[-1][-40:]}" for url, name, ref in found])
        if not dialog.exec():
            return
        if dialog.use_page:
            return self.download_page()
        _, _, _, url, kind, audio, ref = options[max(0, dialog.list.currentRow())]
        chosen = [[u, name, self.headers(u, r)] for i, (u, name, r) in enumerate(found)
                  if dialog.subs.item(i).checkState() == Qt.Checked]
        name = dialog.name.text().strip()
        if not self.confirm_duplicate(url, page, name):
            return
        # a DASH page goes through yt-dlp, which finds its own subtitles
        self.manager.add(url, kind, name, self.headers(url, ref), audio,
                         subs=self.db.get("subtitles", True) if kind == "page" else chosen, page=page)
        self.added()

    def download_page(self, url=None):
        url = url or self.view().url().toString()
        if not url.startswith("http"):
            return
        labels = {"Best quality": 0, "1080p": 1080, "720p": 720, "480p": 480, "360p": 360, "Audio only (MP3)": -1}
        d = QDialog(self)
        d.setWindowTitle("Download page")
        d.setMinimumWidth(460)
        lay = QVBoxLayout(d)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        box = QComboBox()
        box.addItems(labels)
        box.setCurrentText(self.db.get("quality", "Best quality"))
        with_subs = QCheckBox("Download subtitles if the video has them")
        with_subs.setChecked(self.db.get("subtitles", True))
        for w in (label("Download with yt-dlp", "h1"), label(url[:70] + ("…" if len(url) > 70 else ""), "dim"),
                  label("Quality", "dim"), box, with_subs,
                  row(None, button("Cancel", d.reject), button("Download", d.accept, True, glyph="download"))):
            lay.addWidget(w)
        if d.exec():
            self.db.set("quality", box.currentText())
            height = labels[box.currentText()]
            if not self.confirm_duplicate(url, url, "", height):
                return
            self.db.set("subtitles", with_subs.isChecked())
            self.manager.add(url, "page", url, self.headers(url), height=height,
                             subs=with_subs.isChecked(), page=url)
            self.added()

    def confirm_duplicate(self, url, page, title, height=0):
        old = self.manager.duplicate(url, page, title, height)
        if not old:
            return True
        where = "is in your library" if old["status"] == "done" else "is already in your downloads"
        return confirm(self, "Already downloaded", f"“{old['title'][:60]}” {where}.\nDownload it again?",
                       "Download again")

    def added(self):
        self.tick()
        if self.tabs.currentIndex() != DOWNLOADS:
            self.toast.show_message("Download started", "View", lambda: self.tabs.setCurrentIndex(DOWNLOADS))

    def clipboard(self):
        if self.db.get("clipboard", True) and self.isActiveWindow():
            self.check_clipboard()

    def check_clipboard(self):
        text = QApplication.clipboard().text().strip()
        if text == self.clip or not text.startswith(("http://", "https://")) or any(c.isspace() for c in text):
            return
        self.clip = text
        if text == self.view().url().toString() or self.address.hasFocus():
            return
        self.banner_text.setText("Copied link:  " + text[:200])
        self.banner.show()

    # ── downloads ─────────────────────────────────────────
    def page_frame(self, title, *header):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 14)
        lay.setSpacing(14)
        lay.addWidget(row(label(title, "h1"), None, *header))
        return w, lay

    def downloads_page(self):
        w, lay = self.page_frame("Downloads", button("Pause all", self.pause_all, glyph="pause"),
                                 button("Resume all", self.resume_all, glyph="play"))
        holder = QWidget()
        self.card_list = QVBoxLayout(holder)
        self.card_list.setContentsMargins(0, 0, 0, 0)
        self.card_list.setSpacing(10)
        self.card_list.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(holder)
        self.downloads_stack = QStackedWidget()
        self.downloads_stack.addWidget(ui.Empty(
            "download", "Nothing is downloading", "Open a video in the browser and press Download.",
            button("Go to browser", lambda: self.tabs.setCurrentIndex(BROWSER), True)))
        self.downloads_stack.addWidget(scroll)
        lay.addWidget(self.downloads_stack, 1)
        return w

    def toggle_job(self, jid):
        r = self.db.one("select status from downloads where id=?", jid)
        if r:
            (self.manager.pause if r["status"] in ("running", "queued") else self.manager.resume)(jid)
        self.tick()

    def pause_all(self):
        for r in self.db.all("select id from downloads where status in ('queued','running') order by status"):
            self.manager.pause(r["id"])

    def resume_all(self):
        for r in self.db.all("select id from downloads where status in ('paused','error')"):
            self.manager.resume(r["id"])

    def remove_job(self, jid):
        if confirm(self, "Remove download", "Remove this download and its partial file?", "Remove"):
            self.manager.remove(jid)
            self.tick()

    def tick(self):
        self.manager.tick()
        rows = self.db.all("select * from downloads where status!='done' order by id desc")
        ids = [r["id"] for r in rows]
        for jid in [j for j in self.cards if j not in ids]:
            self.cards.pop(jid).deleteLater()
        for r in reversed(rows):
            if r["id"] not in self.cards:
                self.cards[r["id"]] = c = DownloadCard(self, r["id"])
                self.card_list.insertWidget(0, c)
        for r in rows:
            self.cards[r["id"]].update_row(r, self.manager.jobs.get(r["id"]))
        self.downloads_stack.setCurrentIndex(1 if rows else 0)
        self.nav[DOWNLOADS].setText(f"  Downloads  ({len(rows)})" if rows else "  Downloads")
        speed = sum(j.speed for j in self.manager.jobs.values() if j.is_alive())
        self.speed_label.setText(f"↓ {size_text(speed)}/s" if speed else "")

        done = {r["id"]: r["title"] for r in self.db.all("select id,title from downloads where status='done'")}
        if self.done_ids is None:
            self.refresh_files()
        elif set(done) != self.done_ids:
            new = [i for i in done if i not in self.done_ids]
            self.refresh_files()
            if new:
                self.toast.show_message(f"Finished: {done[new[-1]][:60]}", "Play", lambda i=new[-1]: self.play_id(i), 6)
        self.done_ids = set(done)

    # ── library ───────────────────────────────────────────
    def grid(self):
        lst = QListWidget()
        lst.setViewMode(QListWidget.IconMode)
        lst.setIconSize(QSize(224, 126))
        lst.setGridSize(QSize(252, 200))
        lst.setResizeMode(QListWidget.Adjust)
        lst.setMovement(QListWidget.Static)
        lst.setWordWrap(True)
        lst.setContextMenuPolicy(Qt.CustomContextMenu)
        lst.customContextMenuRequested.connect(lambda pos, w=lst: self.menu(w, w.mapToGlobal(pos), w.itemAt(pos)))
        lst.itemDoubleClicked.connect(lambda _, w=lst: self.play(w))
        QShortcut(QKeySequence(Qt.Key_Return), lst, lambda w=lst: self.play(w), context=Qt.WidgetShortcut)
        QShortcut(QKeySequence.Delete, lst, lambda w=lst: self.delete(w), context=Qt.WidgetShortcut)
        return lst

    def library_page(self):
        self.search = QLineEdit(placeholderText="Search library", clearButtonEnabled=True)
        self.search.setMinimumWidth(240)
        self.search.addAction(ui.icon("search", ui.DIM), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(lambda _: self.refresh_files())
        self.sort = QComboBox()
        self.sort.addItems(["Newest", "Name", "Largest"])
        self.sort.currentTextChanged.connect(lambda _: self.refresh_files())
        self.only_fav = QPushButton(ui.icon("star"), "Favorites")
        self.only_fav.setCheckable(True)
        self.only_fav.setStyleSheet(f"QPushButton:checked{{border-color:{ui.ACCENT};background:{ui.LINE}}}")
        self.only_fav.toggled.connect(lambda _: self.refresh_files())
        w, lay = self.page_frame("Library", self.search, self.sort, self.only_fav)
        self.finished = self.grid()
        self.library_empty = ui.Empty("library", "Your library is empty", "Finished downloads appear here.")
        self.library_stack = QStackedWidget()
        self.library_stack.addWidget(self.library_empty)
        self.library_stack.addWidget(self.finished)
        lay.addWidget(self.library_stack, 1)
        self.actions = row(button("Play", lambda: self.play(self.finished), True, glyph="play"),
                           button("Favorite", self.favorite, glyph="star"),
                           button("Move to private", self.hide_file, glyph="lock"),
                           button("Delete", lambda: self.delete(self.finished), glyph="trash"),
                           tool("more", lambda: self.menu(self.finished, self.cursor().pos(),
                                                          self.finished.currentItem()), "More actions"), None,
                           label("Double-click to play · right-click for more", "dim"))
        self.finished.itemSelectionChanged.connect(
            lambda: self.actions.setEnabled(bool(self.finished.selectedItems())))
        self.actions.setEnabled(False)
        lay.addWidget(self.actions)
        return w

    def menu(self, lst, pos, item):
        if not item:
            return
        lst.setCurrentItem(item)
        r = self.selected(lst)
        m = QMenu(self)
        m.addAction(ui.icon("play"), "Play", lambda: self.play(lst))
        if lst is self.finished:
            m.addAction(ui.icon("star"), "Remove favorite" if r["favorite"] else "Add to favorites", self.favorite)
            m.addAction("Rename…", self.rename)
            m.addAction("Add subtitle file…", self.add_subtitle)
            m.addAction("Convert to MP3", self.to_mp3)
            m.addAction("Make ringtone…", self.ringtone)
            m.addSeparator()
            m.addAction(ui.icon("folder"), "Show folder", self.open_folder)
            if r["url"].startswith("http"):
                m.addAction("Copy source link", lambda: QApplication.clipboard().setText(r["url"]))
            m.addAction(ui.icon("lock"), "Move to private", self.hide_file)
        else:
            m.addAction(ui.icon("unlock"), "Restore to library", self.unhide_file)
        m.addSeparator()
        m.addAction(ui.icon("trash"), "Delete…", lambda: self.delete(lst))
        m.exec(pos)

    def selected(self, lst):
        item = lst.currentItem()
        return item and self.db.one("select * from downloads where id=?", item.data(Qt.UserRole))

    def thumb_path(self, jid):
        private = self.db.one("select 1 from downloads where id=? and private=1", jid)
        return core.DATA / ("private/.thumbs" if private else "thumbs") / f"{jid}.jpg"

    def thumbnail(self, r):
        path = Path(r["path"])
        if path.suffix.lower() in AUDIO:
            return ui.placeholder_thumb("volume")
        thumb = self.thumb_path(r["id"])
        if thumb.is_file() and thumb.stat().st_size:
            pm = QPixmap(str(thumb)).scaled(240, 135, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            return pm.copy((pm.width() - 240) // 2, (pm.height() - 135) // 2, 240, 135)
        if not thumb.exists() and r["id"] not in self.thumbing and path.is_file():
            self.thumbing.add(r["id"])
            threading.Thread(target=self.make_thumb, args=(r["id"], path, thumb), daemon=True).start()
        return ui.placeholder_thumb("library")

    def make_thumb(self, jid, path, thumb):
        """Worker thread: one frame from the video; an empty file means it cannot be made."""
        try:
            thumb.parent.mkdir(parents=True, exist_ok=True)
            for seek in ("3", "0"):
                subprocess.run([core.ffmpeg(), "-y", "-loglevel", "quiet", "-ss", seek, "-i", str(path),
                                "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(thumb)],
                               env=core.clean_env(), timeout=60)
                if thumb.is_file() and thumb.stat().st_size:
                    break
            else:
                thumb.touch()
            self.signals.thumb.emit(jid)
        except (OSError, subprocess.SubprocessError, RuntimeError):
            pass  # keeps the placeholder

    def thumb_ready(self, jid):
        self.thumbing.discard(jid)
        r = self.db.one("select * from downloads where id=?", jid)
        for lst in (self.finished, self.private):
            for i in range(lst.count()):
                if r and lst.item(i).data(Qt.UserRole) == jid:
                    lst.item(i).setIcon(QIcon(self.thumbnail(r)))

    def refresh_files(self):
        order = {"Newest": "id desc", "Name": "title collate nocase", "Largest": "total desc"}[self.sort.currentText()]
        query = self.search.text().lower()
        for lst, private in ((self.finished, 0), (self.private, 1)):
            current = lst.currentItem() and lst.currentItem().data(Qt.UserRole)
            lst.clear()
            sql = "select * from downloads where status='done' and private=?"
            if not private and self.only_fav.isChecked():
                sql += " and favorite=1"
            for r in self.db.all(f"{sql} order by {order}", private):
                if not private and query not in r["title"].lower():
                    continue
                path = Path(r["path"])
                meta = f"{path.suffix[1:].upper()} · {size_text(r['total'])}" if path.is_file() else "File is missing"
                if core.sidecars(path):
                    meta += " · CC"
                title = r["title"] if len(r["title"]) <= 28 else r["title"][:26] + "…"
                item = QListWidgetItem(QIcon(self.thumbnail(r)), f"{'★ ' if r['favorite'] else ''}{title}\n{meta}")
                item.setData(Qt.UserRole, r["id"])
                item.setToolTip(r["title"])
                item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
                lst.addItem(item)
                if r["id"] == current:
                    lst.setCurrentItem(item)
        filtered = bool(query) or self.only_fav.isChecked()
        self.library_empty.title.setText("Nothing matches" if filtered else "Your library is empty")
        self.library_empty.hint.setText("Try another search or turn off the Favorites filter." if filtered
                                        else "Finished downloads appear here.")
        self.library_stack.setCurrentIndex(1 if self.finished.count() else 0)
        self.actions.setEnabled(bool(self.finished.selectedItems()))

    def play_id(self, jid):
        r = self.db.one("select * from downloads where id=?", jid)
        if not r or not Path(r["path"]).is_file():
            return self.toast.show_message("The file no longer exists")
        path = r["path"]
        (ImageViewer(self, path) if path.lower().endswith(IMAGES) else VideoPlayer(self, self.db, path)).exec()

    def play(self, lst):
        r = self.selected(lst)
        if r:
            self.play_id(r["id"])

    def favorite(self):
        r = self.selected(self.finished)
        if r:
            self.db.run("update downloads set favorite=1-favorite where id=?", r["id"])
            self.refresh_files()

    def rename(self):
        r = self.selected(self.finished)
        if not r or not Path(r["path"]).is_file():
            return
        name, ok = QInputDialog.getText(self, "Rename", "New name:", text=r["title"])
        if ok and name.strip():
            old = Path(r["path"])
            new = core.unique(old.with_name(core.safe_name(name, old.suffix[1:])))
            old.rename(new)
            core.move_sidecars(old, new)
            self.db.run("update downloads set title=?, path=? where id=?", new.stem, str(new), r["id"])
            self.refresh_files()

    def add_subtitle(self):
        r = self.selected(self.finished)
        if not r or not Path(r["path"]).is_file():
            return
        source, _ = QFileDialog.getOpenFileName(self, "Add subtitle file", str(Path.home()),
                                                "Subtitles (*.srt *.vtt *.ass *.ssa *.ttml)")
        if source:
            video = Path(r["path"])
            name = core.safe_name(Path(source).stem.rsplit(".", 1)[-1][:24], "x")[:-2]
            shutil.copy(source, video.with_name(f"{video.stem}.{name}{Path(source).suffix.lower()}"))
            self.refresh_files()
            self.toast.show_message("Subtitle added")

    def convert(self, r, before, after, title):
        out = core.unique(self.db.folder() / core.safe_name(title, "mp3"))
        cmd = [core.ffmpeg(), "-y", "-loglevel", "error", *before, "-i", r["path"], *after, str(out)]

        def work():
            p = subprocess.run(cmd, capture_output=True, env=core.clean_env())
            if p.returncode:
                out.unlink(missing_ok=True)
                self.signals.converted.emit("Could not convert: " + p.stderr.decode(errors="replace")[-120:])
                return
            size = out.stat().st_size
            self.db.run("insert into downloads(url,kind,title,path,status,done,total,created) "
                        "values('','file',?,?,'done',?,?,?)", out.stem, str(out), size, size, time.time())
            self.signals.converted.emit("")

        self.toast.show_message("Converting to MP3…", seconds=30)
        threading.Thread(target=work, daemon=True).start()

    def conversion_done(self, error):
        if error:
            return self.toast.show_message(error, seconds=8)
        self.toast.hide()
        self.tick()

    def to_mp3(self):
        r = self.selected(self.finished)
        if r and Path(r["path"]).is_file():
            self.convert(r, [], ["-vn", "-c:a", "libmp3lame", "-q:a", "2"], r["title"])

    def ringtone(self):
        r = self.selected(self.finished)
        if not r or not Path(r["path"]).is_file():
            return
        d = QDialog(self)
        d.setWindowTitle("Make ringtone")
        form = QFormLayout(d)
        form.setContentsMargins(22, 20, 22, 18)
        start, length = QSpinBox(maximum=86400, suffix=" s"), QSpinBox(minimum=1, maximum=120, value=30, suffix=" s")
        form.addRow("Start at", start)
        form.addRow("Length", length)
        form.addRow(row(None, button("Cancel", d.reject), button("Create", d.accept, True)))
        if d.exec():
            self.convert(r, ["-ss", str(start.value()), "-t", str(length.value())],
                         ["-vn", "-c:a", "libmp3lame", "-q:a", "2"], r["title"] + " (ringtone)")

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.db.folder())))

    def delete(self, lst):
        r = self.selected(lst)
        if r and confirm(self, "Delete file", f"Permanently delete “{r['title'][:60]}”?"):
            thumb = self.thumb_path(r["id"])
            self.manager.remove(r["id"])
            thumb.unlink(missing_ok=True)
            self.done_ids.discard(r["id"])
            self.refresh_files()

    # ── private folder ────────────────────────────────────
    def private_page(self):
        self.vault = QStackedWidget()
        self.pin = QLineEdit(placeholderText="PIN", echoMode=QLineEdit.Password, alignment=Qt.AlignCenter)
        self.pin2 = QLineEdit(placeholderText="Repeat PIN", echoMode=QLineEdit.Password, alignment=Qt.AlignCenter)
        for field in (self.pin, self.pin2):
            field.setFixedWidth(240)
            field.returnPressed.connect(self.unlock)
        self.lock_screen = ui.Empty("lock", "", "")
        self.unlock_btn = button("", self.unlock, True)
        self.unlock_btn.setFixedWidth(240)
        lay = self.lock_screen.layout()
        for i, widget in enumerate((self.pin, self.pin2, self.unlock_btn)):
            lay.insertWidget(4 + i, widget, alignment=Qt.AlignHCenter)

        content, cl = self.page_frame("Private", button("Lock", self.lock_vault, glyph="lock"))
        self.private = self.grid()
        cl.addWidget(self.private, 1)
        cl.addWidget(row(button("Play", lambda: self.play(self.private), True, glyph="play"),
                         button("Restore to library", self.unhide_file, glyph="unlock"),
                         button("Delete", lambda: self.delete(self.private), glyph="trash"), None))
        self.vault.addWidget(self.lock_screen)
        self.vault.addWidget(content)
        self.lock_vault()
        return self.vault

    def lock_vault(self):
        self.vault.setCurrentIndex(0)
        self.pin.clear()
        self.pin2.clear()
        new = not self.db.get("pin")
        self.lock_screen.title.setText("Create a PIN" if new else "Private folder is locked")
        self.lock_screen.hint.setText("At least 4 characters. It hides files, it does not encrypt them." if new
                                      else "Enter your PIN to see hidden files.")
        self.pin2.setVisible(new)
        self.unlock_btn.setText("Create PIN" if new else "Unlock")

    def unlock(self):
        hashed = lambda pin, salt: hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()
        saved, pin = self.db.get("pin"), self.pin.text()
        if not saved:
            if len(pin) < 4 or pin != self.pin2.text():
                return self.toast.show_message("PINs must match and have at least 4 characters")
            salt = os.urandom(16).hex()
            self.db.set("pin", [salt, hashed(pin, salt)])
        elif not hmac.compare_digest(hashed(pin, saved[0]), saved[1]):
            self.pin.selectAll()
            return self.toast.show_message("Wrong PIN")
        self.pin.clear()
        self.pin2.clear()
        self.vault.setCurrentIndex(1)

    def move_file(self, r, folder, private):
        old = Path(r["path"])
        if not old.is_file():
            return self.toast.show_message("The file no longer exists")
        folder.mkdir(parents=True, exist_ok=True)
        new = core.unique(folder / old.name)
        old_thumb = self.thumb_path(r["id"])
        shutil.move(old, new)
        core.move_sidecars(old, new)
        self.db.run("update downloads set path=?, private=? where id=?", str(new), private, r["id"])
        old_thumb.unlink(missing_ok=True)
        self.refresh_files()
        return True

    def hide_file(self):
        r = self.selected(self.finished)
        if not r:
            return
        if not self.db.get("pin"):
            self.tabs.setCurrentIndex(PRIVATE)
            return self.toast.show_message("Create a PIN first, then move the file again")
        vault = core.DATA / "private"
        vault.mkdir(parents=True, exist_ok=True)
        vault.chmod(0o700)
        if self.move_file(r, vault, 1):
            self.toast.show_message("Moved to the private folder")

    def unhide_file(self):
        r = self.selected(self.private)
        if r and self.move_file(r, self.db.folder(), 0):
            self.toast.show_message("Restored to the library")

    # ── updates ───────────────────────────────────────────
    def check_updates(self, manual):
        def work():
            try:
                release = updates.check()
                self.db.set("update_checked", time.time())
                self.signals.update_found.emit(release, manual)
            except (OSError, ValueError, KeyError):
                if manual:
                    self.signals.update_done.emit("Could not reach GitHub. Check your connection.")
        threading.Thread(target=work, daemon=True).start()

    def update_found(self, release, manual):
        if not release:
            return manual and self.toast.show_message(f"You have the latest version ({__version__})")
        self.release = release
        self.toast.show_message(f"Version {release['version']} is available", "Update", self.start_update, 20)

    def start_update(self):
        release = self.release
        if updates.kind() == "flatpak":  # a sandbox cannot replace itself
            return QDesktopServices.openUrl(QUrl(updates.PAGE))
        self.toast.show_message("Downloading the update…", seconds=600)

        def work():
            try:
                package = updates.download(release, core.DATA / "update")
                self.signals.update_done.emit(updates.install(package))
            except Exception as e:
                self.signals.update_done.emit(f"Update failed: {e}")
        threading.Thread(target=work, daemon=True).start()

    def update_done(self, message):
        if message == "restart":  # the Windows installer is open
            self.close()
            return QApplication.quit()
        self.toast.show_message(message, seconds=10)

    # ── settings ──────────────────────────────────────────
    def settings_page(self):
        w, lay = self.page_frame("Settings")
        folder = label(str(self.db.folder()), "dim")

        def pick():
            path = QFileDialog.getExistingDirectory(self, "Download folder", str(self.db.folder()))
            if path:
                self.db.set("folder", path)
                folder.setText(path)

        clip = QCheckBox("Offer to open or download copied links")
        clip.setChecked(self.db.get("clipboard", True))
        clip.toggled.connect(lambda v: self.db.set("clipboard", v))

        subs = QCheckBox("Download subtitles together with videos")
        subs.setChecked(self.db.get("subtitles", True))
        subs.toggled.connect(lambda v: self.db.set("subtitles", v))
        auto = QCheckBox("Also take auto-generated captions (YouTube and similar), only in these languages:")
        auto.setChecked(self.db.get("auto_subs", False))
        auto.toggled.connect(lambda v: self.db.set("auto_subs", v))
        langs = QLineEdit(self.db.get("sub_langs", "en, hr"), maximumWidth=220)
        langs.editingFinished.connect(lambda: self.db.set("sub_langs", langs.text()))

        block = QCheckBox("Block ads and pop-ups")
        block.setChecked(self.blocking)

        def set_blocking(on):
            self.blocking = on
            self.db.set("block_ads", on)

        block.toggled.connect(set_blocking)

        program = os.environ.get("APPIMAGE", "")  # set by the AppImage runtime
        menu_button = button("", lambda: toggle_menu_entry(), glyph="plus")
        menu_hint = label("" if program else "Available when running the AppImage.", "dim")

        def show_menu_state():
            menu_button.setText("Remove from application menu" if desktop.installed() else "Add to application menu")
            menu_button.setEnabled(bool(program) or desktop.installed())

        def toggle_menu_entry():
            desktop.uninstall() if desktop.installed() else desktop.install(program)
            show_menu_state()

        show_menu_state()

        def wipe():
            if confirm(self, "Clear data", "Delete cookies, cache and history? You will be signed out of websites."):
                self.profile.cookieStore().deleteAllCookies()
                self.profile.clearHttpCache()
                self.cookies.clear()
                self.db.run("delete from history")
                self.toast.show_message("Browsing data cleared")

        auto_update = QCheckBox("Check for updates automatically (contacts GitHub once a day)")
        auto_update.setChecked(self.db.get("auto_update", True))
        auto_update.toggled.connect(lambda v: self.db.set("auto_update", v))
        keys = ("Ctrl+L address  ·  Ctrl+T new tab  ·  Ctrl+W close tab  ·  Ctrl+D download  ·  Ctrl+1–5 sections\n"
                "Player: Space pause  ·  ← → or mouse wheel seek  ·  ↑ ↓ volume  ·  F fullscreen  ·  M mute  ·  H hide controls  ·  V subtitles")
        for c in (card(label("Downloads", "h2"), folder, row(button("Change folder", pick, glyph="folder"), None)),
                  card(label("Subtitles", "h2"), subs, auto, row(langs, None),
                       label("Their look is set in the player, under the Subtitles button.", "dim")),
                  # Flatpak and the Windows installer add their own menu entry
                  *([] if FLATPAK or core.WINDOWS else [card(label("Application menu", "h2"), row(menu_button, None), menu_hint)]),
                  card(label("Browser", "h2"), block, clip,
                       row(button("Clear browsing data", wipe, glyph="trash"), None)),
                  card(label("Updates", "h2"), label(f"Version {__version__}", "dim"), auto_update,
                       row(button("Check for updates", lambda: self.check_updates(True), glyph="reload"), None)),
                  card(label("Keyboard shortcuts", "h2"), label(keys, "dim", True)),
                  label("Only download content you have the right to. DRM-protected content is not supported.",
                        "dim", True)):
            c.setMaximumWidth(760)
            lay.addWidget(c)
        lay.addStretch()
        scroll = QScrollArea(widgetResizable=True)  # the cards do not fit a small window
        scroll.setWidget(w)
        return scroll

    def closeEvent(self, e):
        self.manager.shutdown()
        while self.pages.count():
            view = self.pages.widget(0)
            self.pages.removeTab(0)
            view.page().deleteLater()
            view.deleteLater()
        e.accept()
