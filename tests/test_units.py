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

if sys.platform == "win32":  # the installer makes the Start menu entry
    raise SystemExit
desktop.install('/opt/My Apps/Video-Downloader.AppImage')
text = desktop.entry_path().read_text()
assert 'Exec="/opt/My Apps/Video-Downloader.AppImage"' in text and desktop.installed()
desktop.uninstall()
assert not desktop.installed()
print("OK menu entry")
