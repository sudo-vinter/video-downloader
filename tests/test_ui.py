"""Detection in the real embedded browser and the whole interface, offscreen.
Needs the unpacked system libraries: `. .deps/env.sh` first."""
import os, subprocess, sys, tempfile, threading, time, http.server
from functools import partial
from pathlib import Path
tmp = Path(tempfile.mkdtemp()); os.environ.update(VD_DATA=str(tmp / "d"), QT_QPA_PLATFORM="offscreen", VD_NO_UPDATE="1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from videodownloader import app as vapp, core, player, ui, widgets, window
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QUrl
www = tmp / "www"; www.mkdir()
subprocess.run([core.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=3", "-f", "lavfi", "-i", "sine=d=3",
                "-c:v", "libx264", "-c:a", "aac", "-f", "hls", "-hls_playlist_type", "vod", str(www / "v.m3u8")], check=True)
subprocess.run([core.ffmpeg(), "-loglevel", "error", "-i", str(www / "v.m3u8"), "-c", "copy", str(www / "clip.mp4")], check=True)
(www / "i.html").write_text('<title>Test video</title><video src="clip.mp4" preload="auto"></video>'
                            '<script>document.cookie="s=1";fetch("v.m3u8")</script>')
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(H, directory=str(www)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
app = QApplication([]); app.setStyle("Fusion"); app.setStyleSheet(ui.stylesheet(core.DATA / "ui"))
w = window.Main(); w.db.set("folder", str(tmp / "out")); w.show()
def spin(sec, until=lambda: False):
    end = time.time() + sec
    while time.time() < end and not until():
        app.processEvents(); time.sleep(0.02)
# a player in a cross-origin iframe; playlist and video without an extension
(www / "secret").write_bytes((www / "v.m3u8").read_bytes())
(www / "xhr").write_bytes((www / "v.m3u8").read_bytes())
(www / "frame.html").write_text('<script>fetch("secret");var x=new XMLHttpRequest();x.open("GET","xhr");x.send()</script>')
(www / "outer.html").write_text(f'<iframe src="http://localhost:{srv.server_port}/frame.html"></iframe>')
w.go(f"http://127.0.0.1:{srv.server_port}/outer.html"); spin(10, lambda: len(w.view().media) >= 2)
print("no extension, iframe:", {u.rsplit("/", 1)[1]: v for u, v in w.view().media.items()})
assert sorted(k for _, k in w.view().media.values()) == ["hls", "hls"]
assert all("localhost" in r for r, _ in w.view().media.values())
(www / "hr.vtt").write_text("WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nHello\n")
(www / "hidden").write_text("WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nHi\n")
(www / "t.html").write_text('<video src="clip.mp4" preload="auto"><track kind="subtitles" srclang="hr" src="hr.vtt"></video>'
                            '<script>fetch("hidden")</script>')
w.go(f"http://127.0.0.1:{srv.server_port}/t.html"); spin(12, lambda: len(w.view().subs) >= 2 and any(n == "hr" for _, n in w.view().subs.values())); spin(1)
print("subtitles found:", {u.rsplit("/", 1)[1]: v[1] for u, v in w.view().subs.items()})
assert sorted(v[1] for v in w.view().subs.values()) == ["hidden", "hr"]
assert all(not u.endswith((".vtt", "hidden")) for u in w.view().media)
url = f"http://127.0.0.1:{srv.server_port}/i.html"
w.go(url); spin(10, lambda: any(u.endswith("clip.mp4") for u in w.view().media) and len(w.view().media) >= 2); spin(1)
print("found:", [u.rsplit("/", 1)[1] for u in w.view().media])
assert len(w.view().media) == 2
assert w.headers(url).get("Cookie") == "s=1", w.headers(url)
w.grab().save(str(tmp) + "/shot_browser.png")
w.grab().save(str(tmp) + "/shot_home_page.png")
picked = []
def accept(dialog):
    picked.extend(dialog.list.item(i).text().replace("\n", " | ") for i in range(dialog.list.count()))
    dialog.name.setText("My test")
    dialog.show(); app.processEvents(); dialog.grab().save(str(tmp) + "/shot_chooser.png"); dialog.hide()
    return True
widgets.Chooser.exec = accept
w.choose(); print("offered:", picked)
spin(20, lambda: w.db.one("select 1 from downloads where status='done'"))
spin(3)
r = w.db.one("select * from downloads"); assert r["status"] == "done", dict(r)
w.tabs.setCurrentIndex(2); w.finished.setCurrentRow(0); spin(1.5); w.grab().save(str(tmp) + "/shot_library.png")
# the same video again is recognised
page = w.db.one("select page from downloads where id=?", r["id"])["page"]
assert w.manager.duplicate("http://other", page, "")["id"] == r["id"]
assert w.manager.duplicate("http://other", "http://nowhere/", "Unrelated") is None
w.to_mp3(); spin(10, lambda: w.finished.count() == 2)
assert w.db.one("select count(*) from downloads where status='done'")[0] == 2 and w.finished.count() == 2
assert (core.DATA / "thumbs" / f"{r['id']}.jpg").stat().st_size > 0
def pick(jid):
    for i in range(w.finished.count()):
        if w.finished.item(i).data(window.Qt.UserRole) == jid:
            w.finished.setCurrentRow(i)
pick(r["id"]); w.favorite(); assert w.db.one("select favorite from downloads where id=?", r["id"])[0] == 1
pick(r["id"]); w.hide_file()                       # no PIN yet: goes to the PIN screen
assert w.tabs.currentIndex() == 3 and w.private.count() == 0
spin(0.3); w.grab().save(str(tmp) + "/shot_pin.png")
w.pin.setText("1234"); w.pin2.setText("1234"); w.unlock(); assert w.vault.currentIndex() == 1
w.tabs.setCurrentIndex(2); assert w.vault.currentIndex() == 0
pick(r["id"]); w.hide_file()
assert w.private.count() == 1 and w.finished.count() == 1
assert w.manager.duplicate("http://other", page, "") is None  # private files are never mentioned
w.tabs.setCurrentIndex(3); w.pin.setText("9999"); w.unlock(); assert w.vault.currentIndex() == 0
w.pin.setText("1234"); w.unlock(); assert w.vault.currentIndex() == 1
# paused and failed download cards
w.db.run("insert into downloads(url,kind,title,path,status,done,total,created) values('http://x/a','file','Paused example video','/nonexistent/a','paused',4200000,9000000,0)")
w.db.run("insert into downloads(url,kind,title,path,status,error,created) values('http://x/b','file','Failed example','/nonexistent/b','error','HTTP Error 403: Forbidden',0)")
w.tabs.setCurrentIndex(1); spin(1.5); assert len(w.cards) == 2; w.grab().save(str(tmp) + "/shot_downloads.png")
w.tabs.setCurrentIndex(4); spin(0.3); w.grab().save(str(tmp) + "/shot_settings.png")
w.tabs.setCurrentIndex(0); w.home(); spin(2); w.grab().save(str(tmp) + "/shot_home.png")
for preset in player.PRESETS:
    for size in player.SIZES:
        for lines in player.LINES:
            assert all(Path(f).is_file() for f in player.shader_chain(preset, lines, size)), (preset, size, lines)
# pop-ups: another site is blocked, ad hosts are not even requested
(www / "pop.html").write_text('<title>pop</title><body style="margin:0"><a href="http://example.invalid/x" target="_blank" '
                              'style="display:block;width:100vw;height:100vh">go</a>'
                              '<script>window.open("http://popads.net/y");</script>')
w.tabs.setCurrentIndex(0); w.go(f"http://127.0.0.1:{srv.server_port}/pop.html"); spin(3)
from PySide6.QtTest import QTest
tabs = w.pages.count()
QTest.mouseClick(w.view().focusProxy(), window.Qt.LeftButton, pos=w.view().focusProxy().rect().center()); spin(2)
print("blocked pop-up:", w.blocked_url, "| tabs", tabs, "->", w.pages.count())
assert w.pages.count() == tabs and w.blocked_url == "http://example.invalid/x"
w.close(); print("OK interface")
