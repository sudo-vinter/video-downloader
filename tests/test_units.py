"""File names, ad blocking and the menu entry. No GUI needed."""
import os, sys, tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ.update(VD_DATA=str(tmp / "data"), XDG_DATA_HOME=str(tmp / "share"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from videodownloader import adblock, desktop, naming

url = "https://www.somesite.tv/watch/123/my-show?ep=3"
for title, expected in [
    ("Watch My Show · SomeSite", "My Show - Episode 03"),
    ("My Show Episode 3 English Sub Online Free | SomeSite.tv", "My Show Episode 3"),
    ("Spider-Man - SomeSite", "Spider-Man - Episode 03"),
]:
    got = naming.clean_title(title, url)
    assert got == expected, (title, got)
assert naming.clean_title("A holiday video - part two", "https://example.com/v/9") == "A holiday video - part two"
assert naming.episode_from_url("https://x.tv/show-episode-12") == 12
assert naming.episode_from_url("https://x.tv/keep/2024") is None
print("OK names")

assert adblock.is_blocked("https://sub.popads.net/a.js")
assert not adblock.is_blocked("https://notpopads.net/")
assert not adblock.is_blocked("https://example.com/popads.net")
assert adblock.same_site("https://cdn.example.com/a", "https://www.example.com/b")
assert not adblock.same_site("https://a.co.uk", "https://b.co.uk")
(tmp / "data").mkdir()
(tmp / "data" / "blocklist.txt").write_text("my-ads.example  # added by the user\n")
adblock.load()
assert adblock.is_blocked("http://x.my-ads.example/")
print("OK ad blocking")


# updates: a local server plays the part of GitHub
import hashlib, http.server, json, threading
(tmp / "up").mkdir()
package = os.urandom(3000)
(tmp / "up" / "Video-Downloader-x86_64.AppImage").write_bytes(package)
(tmp / "up" / "SHA256SUMS").write_text(f"{hashlib.sha256(package).hexdigest()}  Video-Downloader-x86_64.AppImage\n")
class Hub(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/latest":
            base = f"http://127.0.0.1:{self.server.server_port}"
            body = json.dumps({"tag_name": "v99.0.1", "body": "notes", "assets": [
                {"name": n, "browser_download_url": f"{base}/{n}"} for n in ("Video-Downloader-x86_64.AppImage", "SHA256SUMS")]}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        else:
            super().do_GET()
hub = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: Hub(*a, directory=str(tmp / "up")))
threading.Thread(target=hub.serve_forever, daemon=True).start()
from videodownloader import updates
updates.API = f"http://127.0.0.1:{hub.server_port}/latest"
assert updates.parse("1.10.2") > updates.parse("1.9.9") and updates.check("99.0.1") is None
release = updates.check("1.0.2"); assert release["version"] == "99.0.1"
updates.kind = lambda: "appimage"
got = updates.download(release, tmp / "dl"); assert got.read_bytes() == package
(tmp / "up" / "Video-Downloader-x86_64.AppImage").write_bytes(b"tampered" + package)
try:
    updates.download(release, tmp / "dl2"); raise SystemExit("a damaged package was accepted")
except RuntimeError as e:
    assert "damaged" in str(e) and not list((tmp / "dl2").glob("*.AppImage"))
current = tmp / "installed.AppImage"; current.write_bytes(b"old"); os.environ["APPIMAGE"] = str(current)
assert "Updated" in updates.install(got) and current.read_bytes() == package
print("OK updates")

if sys.platform == "win32":  # the installer makes the Start menu entry
    raise SystemExit
desktop.install('/opt/My Apps/Video-Downloader.AppImage')
text = desktop.entry_path().read_text()
assert 'Exec="/opt/My Apps/Video-Downloader.AppImage"' in text and desktop.installed()
desktop.uninstall()
assert not desktop.installed()
print("OK menu entry")
