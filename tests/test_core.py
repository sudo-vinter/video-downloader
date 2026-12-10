"""Downloading against a local server: 3 connections, pause/resume, HLS (and AES-128),
yt-dlp, retry after 429, subtitles. No internet and no GUI needed."""
import hashlib, http.server, os, re, subprocess, sys, tempfile, threading, time
from functools import partial
from pathlib import Path
tmp = Path(tempfile.mkdtemp()); os.environ["VD_DATA"] = str(tmp / "data")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from videodownloader import core
www = tmp / "www"; www.mkdir()
ranges = []
seen = {}

class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if "busy" in self.path:  # every address answers 429 twice
            seen[self.path] = seen.get(self.path, 0) + 1
            if seen[self.path] <= 2:
                self.send_response(429); self.send_header("Retry-After", "1"); self.end_headers(); return
        data = Path(self.translate_path(self.path.replace("busy_", ""))).read_bytes()
        m = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        a, b = (int(m[1]), int(m[2] or len(data) - 1)) if m else (0, len(data) - 1)
        ranges.append(self.headers.get("Range"))
        self.send_response(206 if m else 200)
        if m: self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
        self.send_header("Content-Length", str(b - a + 1)); self.end_headers()
        try:
            for i in range(a, b + 1, 65536):
                self.wfile.write(data[i:min(i + 65536, b + 1)])
                if "slow" in self.path: time.sleep(0.02)
        except OSError: pass

srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(H, directory=str(www)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}/"
(www / "slow.mp4").write_bytes(os.urandom(12_000_000))
ff = [core.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=d=6:s=320x240:r=25",
      "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-g", "25", "-c:a", "aac",
      "-f", "hls", "-hls_time", "1", "-hls_playlist_type", "vod"]
subprocess.run(ff + [str(www / "plain.m3u8")], check=True)
(www / "k.key").write_bytes(os.urandom(16))
(tmp / "ki").write_text(f"k.key\n{www / 'k.key'}\n")
subprocess.run(ff + ["-hls_key_info_file", str(tmp / "ki"), "-hls_segment_filename", str(www / "enc%d.ts"),
                     str(www / "enc.m3u8")], check=True)
(www / "master.m3u8").write_text("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=500000,RESOLUTION=320x240\nplain.m3u8\n")

db = core.DB(); db.set("folder", str(tmp / "out")); m = core.Manager(db)
def wait(jid, state="done"):
    for _ in range(600):
        m.tick(); r = db.one("select * from downloads where id=?", jid)
        if r["status"] == state: return r
        assert r["status"] != "error", r["error"]
        time.sleep(0.05)
    raise AssertionError("timeout " + r["status"])

j = m.add(base + "slow.mp4", "file", "big")
time.sleep(0.5); m.pause(j); r = wait(j, "paused")
assert 0 < r["done"] < 12_000_000, r["done"]
ranges.clear(); m.resume(j); r = wait(j)
h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert h(r["path"]) == h(www / "slow.mp4")
assert len([x for x in ranges if x and x != "bytes=0-0"]) == 3
print("OK direct: 3 connections, pause and resume, identical content")
variants, protected = core.parse_master(*core.fetch_text(base + "master.m3u8", {}))
assert variants[0][0] == 240 and not protected
for name in ("master", "plain", "enc"):
    r = wait(m.add(base + name + ".m3u8", "hls", name))
    p = subprocess.run([core.ffmpeg(), "-i", r["path"], "-f", "null", "-"], capture_output=True, text=True)
    assert p.returncode == 0 and "Video: h264" in p.stderr and "Duration: 00:00:06" in p.stderr, p.stderr[-500:]
    print("OK HLS", name)
(www / "drm.m3u8").write_text('#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x"\nplain0.ts\n#EXT-X-ENDLIST\n')
r = wait(m.add(base + "drm.m3u8", "hls", "drm"), "error"); assert "DRM" in r["error"]
print("OK DRM refused")
(www / "page.html").write_text('<html><title>Page</title><video src="slow.mp4"></video></html>')
r = wait(m.add(base + "page.html", "page", "page")); assert h(r["path"]) == h(www / "slow.mp4"), r["path"]
print("OK whole page via yt-dlp")
(www / "q.m3u8").write_text((www / "plain.m3u8").read_text().replace("plain", "busy_plain"))
(www / "m.bin").write_bytes((www / "slow.mp4").read_bytes()[:3_000_000])
r = wait(m.add(base + "busy_q.m3u8", "hls", "busy"))
r = wait(m.add(base + "busy_m.bin", "file", "busy2")); assert h(r["path"]) == h(www / "m.bin")
assert any(v > 2 for v in seen.values())
print("OK 429: waited and retried")
# subtitles: HLS track in segments, plain .srt, rename and delete
(www / "s0.vtt").write_text("WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:900000,LOCAL:00:00:00.000\n\n00:00:00.500 --> 00:00:02.000\nFirst line\n")
(www / "s1.vtt").write_text("WEBVTT\n\n00:00:00.500 --> 00:00:02.000\nFirst line\n\n00:00:03.000 --> 00:00:04.000\nSecond line\n")
(www / "subs.m3u8").write_text("#EXTM3U\n#EXTINF:3,\ns0.vtt\n#EXTINF:3,\ns1.vtt\n#EXT-X-ENDLIST\n")
(www / "x.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello\n")
text = '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",LANGUAGE="hr",URI="subs.m3u8"\n'
assert core.parse_subtitles(text, base + "master.m3u8") == [("hr", base + "subs.m3u8")]
wanted = [[base + "subs.m3u8", "hr", {}], [base + "x.srt", "en", {}], [base + "missing.vtt", "de", {}]]
r = wait(m.add(base + "plain.m3u8", "hls", "subbed", subs=wanted))
video = Path(r["path"]); found = core.sidecars(video)
assert [p.name for p in found] == ["subbed.en.srt", "subbed.hr.vtt"], found
merged = found[1].read_text()
assert merged.count("First line") == 1 and "Second line" in merged, merged
new = video.with_name("renamed.mp4"); video.rename(new); core.move_sidecars(video, new)
assert [p.name for p in core.sidecars(new)] == ["renamed.en.srt", "renamed.hr.vtt"]
db.run("update downloads set path=? where id=?", str(new), r["id"]); m.remove(r["id"])
assert not core.sidecars(new) and not new.exists()
print("OK subtitles")
