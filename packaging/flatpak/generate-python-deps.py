#!/usr/bin/env python3
"""Write python-deps.json: pinned wheels for the Flatpak build (which has no network).

Run again to update yt-dlp and friends: python3 packaging/flatpak/generate-python-deps.py
"""
import json, subprocess, sys, tempfile
from pathlib import Path

PACKAGES = ["yt-dlp[default]", "imageio-ffmpeg", "python-mpv", "deno"]
PYTHON = "3.13"  # of org.kde.Platform 6.10

with tempfile.TemporaryDirectory() as tmp:
    report = Path(tmp) / "report.json"
    platforms = [f"--platform=manylinux{v}_x86_64" for v in ("_2_28", "_2_27", "_2_17", "2014")]
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--dry-run", "--ignore-installed",
                    "--only-binary=:all:", f"--python-version={PYTHON}", *platforms,
                    "--target", tmp, "--report", report, *PACKAGES], check=True)
    wheels = [item["download_info"] for item in json.loads(report.read_text())["install"]]

module = {
    "name": "python-deps",
    "buildsystem": "simple",
    "build-commands": ["pip3 install --no-index --no-deps --no-build-isolation --prefix=/app *.whl"],
    "sources": [{"type": "file", "url": w["url"], "sha256": w["archive_info"]["hashes"]["sha256"]}
                for w in sorted(wheels, key=lambda w: w["url"].rsplit("/", 1)[1])],
}
out = Path(__file__).with_name("python-deps.json")
out.write_text(json.dumps(module, indent=2) + "\n")
print(f"{out.name}: {len(wheels)} wheels")
