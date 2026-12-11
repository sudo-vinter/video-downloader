"""Storage and downloading: direct (3 connections, resume), HLS, yt-dlp as fallback."""
import json, os, re, shutil, sqlite3, subprocess, sys, threading, time
import urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote

WINDOWS = sys.platform == "win32"


def _data_home():
    if WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    # XDG_DATA_HOME matters inside Flatpak, where only the app's own data folder is writable
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


DATA = Path(os.environ.get("VD_DATA") or _data_home() / "video-downloader")
THREADS = 3      # connections per download
MAX_JOBS = 3
SUB_EXT = (".vtt", ".srt", ".ass", ".ssa", ".ttml")
BUSY_TRIES = 8   # 429/503: wait and try again this many times


def retry_delay(error, attempt):
    """Server's Retry-After if given, otherwise 2, 4, 8 … 60 seconds."""
    value = (error.headers or {}).get("Retry-After", "")
    return min(int(value), 300) if value.isdigit() else min(2 ** (attempt + 1), 60)


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def deno():
    local = Path(getattr(sys, "_MEIPASS", "")) / ("deno.exe" if WINDOWS else "deno")
    if local.is_file():
        return str(local)
    try:
        from deno import find_deno_bin
        return find_deno_bin()
    except Exception:
        return shutil.which("deno")


def clean_env():
    """Okolina za vanjske programe: bez PyInstallerovih biblioteka."""
    env = dict(os.environ)
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env


class DB:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.con = sqlite3.connect(DATA / "data.db", check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
        create table if not exists downloads(id integer primary key, url text, kind text, title text,
          path text, status text, done integer default 0, total integer default 0, error text default '',
          headers text default '{}', audio text default '', height integer default 0,
          favorite integer default 0, private integer default 0, created real);
        create table if not exists bookmarks(url text primary key, title text, created real);
        create table if not exists history(id integer primary key, url text, title text, created real);
        create table if not exists settings(key text primary key, value text);
        """)
        columns = [r[1] for r in self.con.execute("pragma table_info(downloads)")]
        if "subs" not in columns:
            self.con.execute("alter table downloads add column subs text default '[]'")
        if "page" not in columns:  # the web page a download came from
            self.con.execute("alter table downloads add column page text default ''")
        # interrupted by closing the app: can be resumed
        self.run("update downloads set status='paused' where status in ('running','queued')")

    def run(self, sql, *args):
        with self.lock, self.con:
            return self.con.execute(sql, args).lastrowid

    def all(self, sql, *args):
        with self.lock:
            return self.con.execute(sql, args).fetchall()

    def one(self, sql, *args):
        rows = self.all(sql, *args)
        return rows[0] if rows else None

    def get(self, key, default=None):
        row = self.one("select value from settings where key=?", key)
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.run("insert or replace into settings values(?,?)", key, json.dumps(value))

    def folder(self):
        path = Path(self.get("folder") or Path.home() / "Videos/Video Downloader")
        path.mkdir(parents=True, exist_ok=True)
        return path


def safe_name(title, ext):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title or "").strip(" .")[:120] or "video"
    # Windows refuses its old device names, with any extension
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        name = "_" + name
    return f"{name}.{ext}"


def unique(path):
    path, n = Path(path), 1
    out = path
    while out.exists() or Path(str(out) + ".part").exists():
        out = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return out


def open_url(url, headers, rng=None):
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("Only http and https links are supported")
    h = dict(headers)
    if rng:
        h["Range"] = rng
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30)


def fetch_text(url, headers, opener=None):
    with (opener(url) if opener else open_url(url, headers)) as r:
        return r.read(5_000_000).decode("utf-8", "replace"), r.url


def parse_master(text, base):
    """Returns (variants [(height, bandwidth, url, audio_url)], is_protected)."""
    protected = bool(re.search(r"#EXT-X-(SESSION-)?KEY:.*(SAMPLE-AES|skd://|widevine|playready)", text, re.I))
    audio = {}
    for line in text.splitlines():
        if line.startswith("#EXT-X-MEDIA:") and "TYPE=AUDIO" in line:
            a = attrs(line)
            if a.get("URI") and (a.get("GROUP-ID") not in audio or a.get("DEFAULT") == "YES"):
                audio[a.get("GROUP-ID")] = urljoin(base, a["URI"])
    out, info = [], None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXT-X-STREAM-INF:"):
            info = attrs(line)
        elif info is not None and line and not line.startswith("#"):
            res = info.get("RESOLUTION", "0x0").lower().split("x")
            out.append((int(res[-1] or 0), int(info.get("BANDWIDTH", 0) or 0),
                        urljoin(base, line), audio.get(info.get("AUDIO"), "")))
            info = None
    return sorted(out, reverse=True), protected


def parse_subtitles(text, base):
    """Subtitle tracks of an HLS master playlist: [(label, url)]."""
    out = []
    for line in text.splitlines():
        if line.startswith("#EXT-X-MEDIA:") and "TYPE=SUBTITLES" in line:
            a = attrs(line)
            if a.get("URI"):
                out.append((a.get("LANGUAGE") or a.get("NAME") or "sub", urljoin(base, a["URI"])))
    return out


def sidecars(video):
    """Subtitle files that belong to a video: name.vtt, name.en.srt …"""
    video = Path(video)
    pattern = re.compile(re.escape(video.stem) + r"(\.[^.]+)?\.(vtt|srt|ass|ssa|ttml)$", re.I)
    if not video.parent.is_dir():
        return []
    return sorted(p for p in video.parent.iterdir() if pattern.match(p.name))


def move_sidecars(old, new):
    """Subtitles follow their video when it is renamed or moved."""
    old, new = Path(old), Path(new)
    for sub in sidecars(old):
        shutil.move(sub, new.parent / (new.stem + sub.name[len(old.stem):]))


def merge_vtt(parts):
    """Join the WebVTT segments of an HLS subtitle track, dropping repeated cues."""
    cues = {}
    for text in parts:
        for block in re.split(r"\n\s*\n", text.replace("\r", "")):
            if "-->" in block:
                cues.setdefault(block.strip(), None)
    return "WEBVTT\n\n" + "\n\n".join(cues) + "\n"


def attrs(line):
    return {k: v.strip('"') for k, v in re.findall(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', line.split(":", 1)[1])}


class Stop(Exception):
    pass


class Job(threading.Thread):
    def __init__(self, db, jid):
        super().__init__(daemon=True)
        self.db, self.jid = db, jid
        self.row = dict(db.one("select * from downloads where id=?", jid))
        self.headers = json.loads(self.row["headers"] or "{}")
        self.stop = threading.Event()
        self.done, self.total = self.row["done"], self.row["total"]
        self.speed, self._last = 0, (time.time(), self.done)
        self.note, self.throttled = "", False
        self.lock = threading.Lock()
        self.work = DATA / "parts" / str(jid)

    def check(self):
        if self.stop.is_set():
            raise Stop

    def wait(self, delay):
        self.throttled = True
        self.note = f"Server is busy (too many requests), retrying in {delay} s"
        if self.stop.wait(delay):
            raise Stop
        self.note = ""

    def open(self, url, rng=None):
        for attempt in range(BUSY_TRIES + 1):
            self.check()
            try:
                return open_url(url, self.headers, rng)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503) or attempt == BUSY_TRIES:
                    raise
                self.wait(retry_delay(e, attempt))

    def add(self, n):
        with self.lock:
            self.done += n
            t, d = self._last
            if time.time() - t >= 1:
                self.speed = (self.done - d) / (time.time() - t)
                self._last = (time.time(), self.done)

    def run(self):
        try:
            self.work.mkdir(parents=True, exist_ok=True)
            kind = self.row["kind"]
            out = {"hls": self.hls, "page": self.page}.get(kind, self.direct)()
            if kind != "page" and out.suffix.lower() not in (".mp3", ".m4a"):
                self.subtitles(out)
            shutil.rmtree(self.work, ignore_errors=True)
            size = out.stat().st_size
            self.db.run("update downloads set status='done', path=?, done=?, total=?, error='' where id=?",
                        str(out), size, size, self.jid)
        except Stop:
            self.db.run("update downloads set status='paused', done=?, total=? where id=?",
                        self.done, self.total, self.jid)
        except Exception as e:
            msg = str(e).replace("ERROR: ", "")[:300]
            self.db.run("update downloads set status='error', done=?, total=?, error=? where id=?",
                        self.done, self.total, msg, self.jid)

    # ── subtitles ─────────────────────────────────────────
    def subtitles(self, video):
        """Saved next to the video. A broken subtitle never fails the video."""
        used = set()
        for url, label, headers in json.loads(self.row.get("subs") or "[]"):
            try:
                self.note = "Downloading subtitles"
                text, ext = self.subtitle_text(url, headers)
            except Stop:
                raise
            except Exception:
                continue
            tag = re.sub(r"[^\w-]+", "_", label).strip("_")[:24] or "sub"
            name, n = tag, 2
            while name.lower() in used:
                name, n = f"{tag}_{n}", n + 1
            used.add(name.lower())
            video.with_name(f"{video.stem}.{name}{ext}").write_text(text, encoding="utf-8")
        self.note = ""

    def subtitle_text(self, url, headers):
        def get(address):
            with open_url(address, headers) as r:
                return r.read(10_000_000).decode("utf-8-sig", "replace"), r.url
        self.check()
        text, base = get(url)
        if text.startswith("#EXTM3U"):
            parts = []
            for line in text.splitlines():
                if line.strip() and not line.startswith("#"):
                    self.check()
                    parts.append(get(urljoin(base, line.strip()))[0])
            text = merge_vtt(parts)
        if "#xywh=" in text:
            raise ValueError("preview thumbnails, not subtitles")
        if text.lstrip().startswith("WEBVTT"):
            return text, ".vtt"
        if "[Script Info]" in text:
            return text, ".ass"
        if "<tt" in text[:600]:
            return text, ".ttml"
        if "-->" in text:
            return text, ".srt"
        raise ValueError("not a subtitle file")

    # ── direct file ───────────────────────────────────────
    def direct(self):
        url, target = self.row["url"], Path(self.row["path"])
        try:
            with self.open(url, "bytes=0-0") as r:
                m = re.match(r"bytes 0-0/(\d+)", r.headers.get("Content-Range", ""))
                ranged, size = bool(m) and r.status == 206, int(m[1]) if m else 0
        except urllib.error.HTTPError as e:
            if e.code != 416:
                raise
            ranged, size = False, 0
        part = Path(str(target) + ".part")
        if not ranged or size < 1_000_000:
            self.done = 0
            with self.open(url) as r, open(part, "wb") as f:
                if "text/html" in r.headers.get("Content-Type", ""):
                    raise RuntimeError("The link points to a web page, not a file")
                self.total = int(r.headers.get("Content-Length") or 0)
                while chunk := r.read(65536):
                    self.check()
                    f.write(chunk)
                    self.add(len(chunk))
            if self.total and self.done < self.total:
                raise RuntimeError("Connection dropped before the end")
        else:
            self.ranged(url, part, size)
        part.replace(target)
        return target

    def ranged(self, url, part, size):
        state_file = self.work / "ranges.json"
        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() and part.exists() else None
        if not state or state["size"] != size:
            step = size // THREADS
            state = {"size": size, "parts": [[i * step, i * step, size if i == THREADS - 1 else (i + 1) * step]
                                             for i in range(THREADS)]}
            with open(part, "wb") as f:
                f.truncate(size)
        self.total = size
        self.done = sum(cur - start for start, cur, _ in state["parts"])
        self._last = (time.time(), self.done)
        errors = []

        def worker(p):
            try:
                if p[1] >= p[2]:
                    return
                with self.open(url, f"bytes={p[1]}-{p[2] - 1}") as r, open(part, "r+b", buffering=0) as f:
                    if r.status != 206:
                        raise RuntimeError("The server refused to resume the download")
                    f.seek(p[1])
                    while p[1] < p[2] and not self.stop.is_set() and not errors:
                        chunk = r.read(min(65536, p[2] - p[1]))
                        if not chunk:
                            raise RuntimeError("Connection dropped before the end")
                        f.write(chunk)
                        p[1] += len(chunk)
                        self.add(len(chunk))
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(p,), daemon=True) for p in state["parts"]]
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads):
            time.sleep(0.5)
            state_file.write_text(json.dumps(state), encoding="utf-8")
        state_file.write_text(json.dumps(state), encoding="utf-8")
        self.check()
        if errors:
            raise errors[0]

    # ── HLS ───────────────────────────────────────────────
    def hls(self):
        target = Path(self.row["path"])
        lists = [self.row["url"]] + ([self.row["audio"]] if self.row["audio"] else [])
        plans, files = [], []
        for n, url in enumerate(lists):
            text, base = fetch_text(url, self.headers, self.open)
            variants, protected = parse_master(text, base)
            if protected:
                raise RuntimeError("The video is protected (DRM) and cannot be downloaded")
            if variants:
                text, base = fetch_text(variants[0][2], self.headers, self.open)
                if parse_master(text, base)[1]:
                    raise RuntimeError("The video is protected (DRM) and cannot be downloaded")
            if "#EXT-X-BYTERANGE" in text or "BYTERANGE=" in text:
                raise RuntimeError("BYTERANGE playlist: use 'Download page'")
            if "#EXT-X-ENDLIST" not in text:
                raise RuntimeError("Live streams are not supported")
            lines = []
            for i, line in enumerate(text.splitlines()):
                line = line.strip()
                m = re.search(r'URI="([^"]*)"', line)
                if line.startswith(("#EXT-X-KEY", "#EXT-X-MAP")) and m:
                    name = f"{n}_x{i}.bin"
                    files.append((urljoin(base, m[1]), self.work / name))
                    line = line.replace(m[0], f'URI="{name}"')
                elif line and not line.startswith("#"):
                    ext = os.path.splitext(urlsplit(line).path)[1].lower()
                    name = f"{n}_{i}{ext if ext in ('.ts', '.m4s', '.mp4', '.m4a', '.aac', '.m4v', '.vtt') else '.ts'}"
                    files.append((urljoin(base, line), self.work / name))
                    line = name
                lines.append(line)
            playlist = self.work / f"{n}.m3u8"
            playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")
            plans.append(playlist)

        # progress is in bytes; the total is estimated from the finished segments
        have = [f for _, f in files if f.exists()]
        self.done = sum(f.stat().st_size for f in have)
        self._last = (time.time(), self.done)
        todo, count, errors = [x for x in files if not x[1].exists()], [len(have)], []

        def worker(number):
            while not self.stop.is_set() and not errors:
                if self.throttled and number:  # after a 429 continue with one connection
                    return
                with self.lock:
                    if not todo:
                        return
                    url, dest = todo.pop(0)
                for attempt in range(3):
                    try:
                        with self.open(url) as r:
                            data = r.read()
                        tmp = dest.with_suffix(".tmp")
                        tmp.write_bytes(data)
                        tmp.replace(dest)
                        self.add(len(data))
                        with self.lock:
                            count[0] += 1
                            self.total = self.done * len(files) // count[0]
                        break
                    except Stop:
                        return
                    except Exception as e:
                        if attempt == 2:
                            errors.append(e)

        threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(THREADS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.check()
        if errors:
            raise errors[0]
        cmd = [ffmpeg(), "-y", "-loglevel", "error"]
        for p in plans:
            cmd += ["-protocol_whitelist", "file,crypto,data", "-allowed_extensions", "ALL"]
            cmd += ["-i", str(p)]
        cmd += ["-map", "0:v?", "-map", "0:a?"] if len(plans) == 1 else ["-map", "0:v", "-map", "1:a"]
        self.mux(cmd + ["-c", "copy", "-movflags", "+faststart"], target)
        return target

    def mux(self, cmd, target):
        tmp = self.work / ("out" + target.suffix)
        log = self.work / "ffmpeg.log"
        with open(log, "wb") as err:
            p = subprocess.Popen(cmd + [str(tmp)], stderr=err, env=clean_env())
            while p.poll() is None:
                if self.stop.is_set():
                    p.kill()
                    raise Stop
                time.sleep(0.2)
        if p.returncode:
            raise RuntimeError("FFmpeg: " + log.read_text(encoding="utf-8", errors="replace")[-250:])
        shutil.move(tmp, target)

    # ── whole pages: yt-dlp ───────────────────────────────
    def page(self):
        import yt_dlp
        folder = Path(self.row["path"]).parent
        height, parts = self.row["height"], {}

        def hook(d):
            self.check()
            parts[d.get("filename")] = (d.get("downloaded_bytes") or 0,
                                        d.get("total_bytes") or d.get("total_bytes_estimate") or 0)
            self.done = sum(a for a, _ in parts.values())
            self.total = sum(b for _, b in parts.values())
            self.speed = d.get("speed") or 0

        limit = f"[height<=?{height}]" if height > 0 else ""
        opts = {
            "format": "ba/b" if height < 0 else f"bv*{limit}+ba/b{limit}/b",
            "outtmpl": str(folder / "%(title).100B [%(id).40B].%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True, "noprogress": True,
            "progress_hooks": [hook], "ffmpeg_location": ffmpeg(), "http_headers": dict(self.headers),
            "concurrent_fragment_downloads": THREADS, "merge_output_format": "mp4",
            "retries": BUSY_TRIES, "fragment_retries": BUSY_TRIES, "extractor_retries": 3,
            "retry_sleep_functions": {k: lambda n: min(2 ** (n + 1), 60) for k in ("http", "fragment", "extractor")},
        }
        cookie = opts["http_headers"].pop("Cookie", None)
        if deno():
            opts["js_runtimes"] = {"deno": {"path": deno()}}
        if height >= 0 and json.loads(self.row.get("subs") or "false"):
            auto = self.db.get("auto_subs", False)
            wanted = [x.strip() for x in self.db.get("sub_langs", "en, hr").split(",") if x.strip()]
            opts.update(writesubtitles=True, writeautomaticsub=auto, subtitlesformat="vtt/srt/best",
                        # auto-generated captions exist in ~100 languages: only take the preferred ones
                        subtitleslangs=[f"{x}.*" for x in wanted] if auto else ["all", "-live_chat"])
        if height < 0:
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
        for attempt in range(BUSY_TRIES + 1):
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    if cookie:
                        ydl.params["http_headers"]["Cookie"] = cookie
                    info = ydl.extract_info(self.row["url"])
                    out = Path(info["requested_downloads"][0]["filepath"])
                break
            except Exception as e:
                self.check()
                if "subtitle" in str(e).lower() and opts.pop("writesubtitles", False):
                    opts["writeautomaticsub"] = False  # get the video without them
                    continue
                if "HTTP Error 429" not in str(e) or attempt == BUSY_TRIES:
                    raise
                opts["concurrent_fragment_downloads"] = 1
                self.wait(min(2 ** (attempt + 1), 60))
        self.db.run("update downloads set title=? where id=?", info.get("title") or out.stem, self.jid)
        return out


class Manager:
    def __init__(self, db):
        self.db, self.jobs = db, {}

    def add(self, url, kind, title, headers=None, audio="", height=0, subs=None, page=""):
        ext = "mp4"
        if kind == "file":
            tail = unquote(urlsplit(url).path).rsplit("/", 1)[-1]
            m = re.search(r"\.(mp4|webm|mkv|mov|m4v|mp3|m4a|aac|ogg|flv|3gp|jpg|jpeg|png|gif|webp)$", tail, re.I)
            ext = m[1].lower() if m else "mp4"
            title = title or (tail[:m.start()] if m else tail)
        taken = {r[0] for r in self.db.all("select path from downloads")}
        path = unique(self.db.folder() / safe_name(title, ext))
        n = 1
        while str(path) in taken:
            path = unique(path.with_name(f"{Path(safe_name(title, ext)).stem} ({n}).{ext}"))
            n += 1
        jid = self.db.run("insert into downloads(url,kind,title,path,status,headers,audio,height,subs,page,created) "
                          "values(?,?,?,?,'queued',?,?,?,?,?,?)", url, kind, title or url, str(path),
                          json.dumps(headers or {}), audio, height, json.dumps(subs if subs is not None else []),
                          page, time.time())
        self.tick()
        return jid

    def duplicate(self, url, page, title, height=0):
        """An earlier download of the same video, or None."""
        page = page.split("#")[0]
        for r in self.db.all("select * from downloads where private=0 order by id desc"):
            same = (r["url"] == url and r["height"] == height) or (page and r["page"].split("#")[0] == page) \
                or (title and r["title"].casefold() == title.casefold())
            if same and (r["status"] != "done" or Path(r["path"]).is_file()):
                return r
        return None

    def tick(self):
        """Start queued jobs; the UI calls this on a timer."""
        self.jobs = {k: j for k, j in self.jobs.items() if j.is_alive()}
        for row in self.db.all("select id from downloads where status='queued' order by id"):
            if len(self.jobs) >= MAX_JOBS:
                break
            if row[0] in self.jobs:
                continue
            self.db.run("update downloads set status='running' where id=?", row[0])
            self.jobs[row[0]] = job = Job(self.db, row[0])
            job.start()

    def pause(self, jid):
        if jid in self.jobs:
            self.jobs[jid].stop.set()
        else:
            self.db.run("update downloads set status='paused' where id=? and status='queued'", jid)

    def resume(self, jid):
        if jid not in self.jobs or not self.jobs[jid].is_alive():
            self.db.run("update downloads set status='queued', error='' where id=?", jid)
            self.tick()

    def remove(self, jid, delete_file=True):
        job = self.jobs.pop(jid, None)
        if job:
            job.stop.set()
            job.join(10)
        row = self.db.one("select path,status from downloads where id=?", jid)
        if row:
            Path(row["path"] + ".part").unlink(missing_ok=True)
            if delete_file and row["status"] == "done":
                for sub in sidecars(row["path"]):
                    sub.unlink(missing_ok=True)
                Path(row["path"]).unlink(missing_ok=True)
        shutil.rmtree(DATA / "parts" / str(jid), ignore_errors=True)
        self.db.run("delete from downloads where id=?", jid)

    def shutdown(self):
        for job in self.jobs.values():
            job.stop.set()
        for job in self.jobs.values():
            job.join(5)
