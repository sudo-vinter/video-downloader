"""Dialogs and the download card."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import *

from . import ui
from .ui import button, label, row, tool


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def time_text(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def confirm(parent, title, text, yes="Delete"):
    box = QMessageBox(QMessageBox.NoIcon, title, text, parent=parent)
    ok = box.addButton(yes, QMessageBox.AcceptRole)
    ok.setObjectName("accent")
    box.addButton("Cancel", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is ok


class ImageViewer(QDialog):
    def __init__(self, parent, path):
        super().__init__(parent)
        self.setWindowTitle(Path(path).stem)
        pic = QLabel(alignment=Qt.AlignCenter)
        pic.setPixmap(QPixmap(path).scaled(900, 600, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        QVBoxLayout(self).addWidget(pic)


class Chooser(QDialog):
    """One dialog for everything: which video, which name."""

    def __init__(self, parent, title, options, subtitles=()):
        super().__init__(parent)
        self.setWindowTitle("Download video")
        self.setMinimumWidth(540)
        self.use_page = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        count = len(options)
        lay.addWidget(label(f"{count} video{'s' if count > 1 else ''} found", "h1"))
        self.list = QListWidget()
        self.list.setIconSize(QSize(22, 22))
        for text, detail in options:
            self.list.addItem(QListWidgetItem(ui.icon("play", ui.ACCENT), f"{text}\n{detail}"))
        self.list.setCurrentRow(0)
        self.list.setFixedHeight(min(5, count) * 62 + 8)
        self.list.itemDoubleClicked.connect(lambda _: self.accept())
        lay.addWidget(self.list)
        self.subs = QListWidget()
        for name in subtitles:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.subs.addItem(item)
        if subtitles:
            lay.addWidget(label(f"Subtitles ({len(subtitles)})", "dim"))
            self.subs.setFixedHeight(min(4, len(subtitles)) * 38 + 6)
            lay.addWidget(self.subs)
        lay.addWidget(label("File name", "dim"))
        self.name = QLineEdit(title[:100])
        self.name.returnPressed.connect(self.accept)
        lay.addWidget(self.name)
        lay.addWidget(row(button("Not the right one? Try yt-dlp", self.page, link=True), None,
                          button("Cancel", self.reject), button("Download", self.accept, True, glyph="download")))

    def page(self):
        self.use_page = True
        self.accept()


class DownloadCard(QFrame):
    def __init__(self, app, jid):
        super().__init__(objectName="card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 10, 12)
        mid = QVBoxLayout()
        mid.setSpacing(6)
        self.title, self.info = label("", "h2"), label("", "dim")
        for w in (self.title, self.info):
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.bar = QProgressBar(textVisible=False)
        for w in (self.title, self.bar, self.info):
            mid.addWidget(w)
        lay.addLayout(mid, 1)
        self.toggle = tool("pause", lambda: app.toggle_job(jid), "Pause")
        lay.addWidget(self.toggle)
        lay.addWidget(tool("close", lambda: app.remove_job(jid), "Remove"))
        self.state = ""

    def update_row(self, r, job):
        done, total = (job.done, job.total) if job else (r["done"], r["total"])
        self.title.setText(r["title"][:140])
        self.title.setToolTip(r["url"])
        percent = int(done * 100 / total) if total else 0
        self.bar.setRange(0, 0 if r["status"] == "running" and not total else 100)
        self.bar.setValue(percent)
        self.bar.setVisible(r["status"] != "error")
        active = r["status"] in ("running", "queued")
        if self.state != r["status"]:
            self.state = r["status"]
            self.toggle.setIcon(ui.icon("pause" if active else "reload" if r["status"] == "error" else "play"))
            self.toggle.setToolTip("Pause" if active else "Try again" if r["status"] == "error" else "Resume")
        text = {"queued": "Waiting in queue", "running": f"{percent}%" if total else "Starting…",
                "paused": "Paused", "error": r["error"]}[r["status"]]
        if job and r["status"] == "running" and job.note:
            text = job.note
        parts = [text[:150]]
        if done:
            parts.append(size_text(done) + (f" of {size_text(total)}" if total else ""))
        if job and r["status"] == "running" and job.speed:
            parts.append(f"{size_text(job.speed)}/s")
            if total > done:
                parts.append(f"{time_text((total - done) / job.speed)} left")
        self.info.setText("  ·  ".join(parts))
        name = "error" if r["status"] == "error" else "dim"
        if self.info.objectName() != name:
            self.info.setObjectName(name)
            self.info.style().polish(self.info)
