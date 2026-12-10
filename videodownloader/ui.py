"""Theme, icons and small reusable widgets."""
from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget)

BG, SIDE, CARD, LINE = "#0f1115", "#14171d", "#1a1e26", "#262b36"
TEXT, DIM, ACCENT, ACCENT_HI = "#eceef3", "#8b93a5", "#ff5a66", "#ff7680"

# 24×24 stroke icons
PATHS = {
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "download": '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    "library": '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M10 9l5 3-5 3z"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',
    "unlock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 017.7-1.5"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
    "back": '<path d="M15 5l-7 7 7 7"/>', "forward": '<path d="M9 5l7 7-7 7"/>',
    "reload": '<path d="M20 12a8 8 0 11-2.4-5.7M20 4v5h-5"/>',
    "home": '<path d="M4 11l8-7 8 7M6 10v10h12V10"/>',
    "star": '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8-4.3-4.1 5.9-.8z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>', "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "bookmark": '<path d="M7 4h10v16l-5-4-5 4z"/>',
    "history": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "play": '<path d="M8 5l11 7-11 7z"/>', "pause": '<path d="M9 5v14M15 5v14"/>',
    "trash": '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
    "more": '<path d="M5 12h.01M12 12h.01M19 12h.01"/>',
    "folder": '<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
    "rewind": '<path d="M11 6l-7 6 7 6zM20 6l-7 6 7 6z"/>', "skip": '<path d="M13 6l7 6-7 6zM4 6l7 6-7 6z"/>',
    "volume": '<path d="M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 010 6M18.5 6.5a8 8 0 010 11"/>',
    "mute": '<path d="M4 9v6h4l5 4V5L8 9zM16 9l5 6M21 9l-5 6"/>',
    "full": '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    "sparkle": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7z"/>',
    "check": '<path d="M5 13l4 4L19 7"/>',
}


def pixmap(name, color=TEXT, size=20, fill="none"):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="{fill}" stroke="{color}" '
           f'stroke-width="{2.4 if name == "more" else 1.8}" stroke-linecap="round" stroke-linejoin="round">'
           f'{PATHS[name]}</svg>')
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pm.setDevicePixelRatio(2)
    return pm


def icon(name, color=TEXT, fill="none"):
    out = QIcon(pixmap(name, color, 20, fill))
    out.addPixmap(pixmap(name, "#4a5060", 20, "none"), QIcon.Disabled)
    return out


STYLE = f"""
* {{ outline: 0; }}
QWidget {{ background:{BG}; color:{TEXT}; font-size:14px; }}
QLabel, QCheckBox {{ background:transparent; }}
QToolTip {{ background:{CARD}; color:{TEXT}; border:1px solid {LINE}; padding:5px 8px; }}
#side {{ background:{SIDE}; border-right:1px solid {LINE}; }}
#side QWidget {{ background:transparent; }}
#nav {{ background:transparent; border:0; border-radius:10px; padding:11px 12px; text-align:left; color:{DIM}; }}
#nav:hover {{ background:{CARD}; color:{TEXT}; }}
#nav:checked {{ background:{CARD}; color:{TEXT}; font-weight:600; }}
QLineEdit, QComboBox {{ background:{CARD}; border:1px solid {LINE}; border-radius:10px; padding:8px 12px;
  selection-background-color:{ACCENT}; }}
QLineEdit:focus {{ border-color:{ACCENT}; }}
QComboBox::drop-down {{ border:0; width:22px; }}
QComboBox QAbstractItemView {{ background:{CARD}; border:1px solid {LINE}; selection-background-color:{LINE}; }}
QPushButton {{ background:{CARD}; border:1px solid {LINE}; border-radius:10px; padding:8px 16px; }}
QPushButton:hover {{ background:{LINE}; }}
QPushButton:focus {{ border-color:{ACCENT}; }}
QPushButton#accent {{ background:{ACCENT}; border-color:{ACCENT}; color:white; font-weight:700; }}
QPushButton#accent:hover {{ background:{ACCENT_HI}; }}
QPushButton#accent:disabled {{ background:{CARD}; border-color:{LINE}; color:#59606f; }}
QPushButton#link {{ background:transparent; border:0; color:{DIM}; padding:6px; }}
QPushButton#link:hover {{ color:{TEXT}; }}
QToolButton {{ background:transparent; border:0; border-radius:9px; padding:7px; }}
QToolButton:hover {{ background:{LINE}; }}
QToolButton:checked {{ background:{LINE}; }}
#card {{ background:{CARD}; border:1px solid {LINE}; border-radius:14px; }}
#card QLabel, #card QCheckBox, #card QWidget {{ background:transparent; }}
#h1 {{ font-size:24px; font-weight:700; }}
#h2 {{ font-size:15px; font-weight:600; }}
#dim {{ color:{DIM}; font-size:12px; }}
#error {{ color:{ACCENT}; font-size:12px; }}
QProgressBar {{ background:{LINE}; border:0; border-radius:3px; max-height:6px; min-height:6px; }}
QProgressBar::chunk {{ background:{ACCENT}; border-radius:3px; }}
QProgressBar#load {{ background:transparent; max-height:2px; min-height:2px; border-radius:0; }}
QTabWidget::pane {{ border:0; border-top:1px solid {LINE}; }}
QTabBar {{ background:{BG}; }}
QTabBar::tab {{ background:transparent; color:{DIM}; padding:7px 10px 7px 14px; margin:4px 2px; border-radius:9px;
  min-width:110px; max-width:190px; }}
QTabBar::tab:selected {{ background:{CARD}; color:{TEXT}; }}
QListWidget {{ background:transparent; border:0; }}
QListWidget::item {{ border:1px solid transparent; border-radius:12px; padding:8px; }}
QListWidget::item:hover {{ background:{CARD}; }}
QListWidget::item:selected {{ background:{CARD}; border-color:{ACCENT}; color:{TEXT}; }}
QScrollArea {{ border:0; background:transparent; }}
QScrollBar:vertical {{ background:transparent; width:10px; margin:0; }}
QScrollBar::handle:vertical {{ background:{LINE}; border-radius:5px; min-height:36px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background:none; height:0; }}
QMenu {{ background:{CARD}; border:1px solid {LINE}; border-radius:10px; padding:6px; }}
QMenu::item {{ padding:8px 26px 8px 12px; border-radius:7px; }}
QMenu::item:selected {{ background:{LINE}; }}
QMenu::separator {{ height:1px; background:{LINE}; margin:5px 8px; }}
QCheckBox {{ spacing:10px; }}
QCheckBox::indicator {{ width:14px; height:14px; border-radius:5px; border:2px solid #59606f; }}
QCheckBox::indicator:checked {{ background:{ACCENT}; border-color:{ACCENT}; }}
QSlider::groove:horizontal {{ background:{LINE}; height:4px; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{ACCENT}; border-radius:2px; }}
QSlider::handle:horizontal {{ background:white; width:12px; margin:-4px 0; border-radius:6px; }}
#toast {{ background:#232834; border:1px solid #343b4a; border-radius:12px; }}
#toast QLabel {{ background:transparent; }}
#banner {{ background:#232834; border-radius:12px; }}
#banner QLabel {{ background:transparent; }}
"""


def label(text="", name="", wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, fn, accent=False, tip="", glyph="", link=False):
    b = QPushButton(text)
    b.clicked.connect(lambda: fn())
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip)
    b.setAutoDefault(False)
    if accent or link:
        b.setObjectName("accent" if accent else "link")
    if glyph:
        b.setIcon(icon(glyph, "white" if accent else TEXT))
    return b


def tool(glyph, fn, tip, size=20):
    b = QToolButton()
    b.setIcon(icon(glyph))
    b.setIconSize(QSize(size, size))
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip)
    b.clicked.connect(lambda: fn())
    return b


def row(*widgets, spacing=8):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(spacing)
    for x in widgets:
        h.addStretch(1) if x is None else h.addWidget(x)
    return w


def card(*widgets):
    frame = QFrame(objectName="card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(10)
    for w in widgets:
        lay.addWidget(w)
    return frame


class Empty(QWidget):
    """Centered icon, title and hint shown instead of an empty list."""

    def __init__(self, glyph, title, hint, *actions):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addStretch()
        pic = QLabel(alignment=Qt.AlignCenter)
        pic.setPixmap(pixmap(glyph, DIM, 52))
        self.title, self.hint = label(title, "h2"), label(hint, "dim", True)
        for w in (pic, self.title, self.hint):
            w.setAlignment(Qt.AlignCenter)
            lay.addWidget(w)
        if actions:
            lay.addWidget(row(None, *actions, None))
        lay.addStretch()


class Toast(QFrame):
    """Short, non-blocking message at the bottom of the window."""

    def __init__(self, parent):
        super().__init__(parent, objectName="toast")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 10, 10)
        self.text = QLabel()
        self.text.setTextFormat(Qt.PlainText)
        self.action = button("", self.run)
        lay.addWidget(self.text)
        lay.addWidget(self.action)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide)
        self.fn = None
        parent.installEventFilter(self)
        self.hide()

    def show_message(self, text, action="", fn=None, seconds=4):
        self.fn = fn
        self.text.setText(text if len(text) < 110 else text[:107] + "…")
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.show()
        self.place()
        self.raise_()
        self.timer.start(seconds * 1000)

    def run(self):
        self.hide()
        if self.fn:
            self.fn()

    def place(self):
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 72)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and self.isVisible():
            self.place()
        return False


def stylesheet(folder):
    """Qt style sheets need image files for the tab close button."""
    folder.mkdir(parents=True, exist_ok=True)
    rules = ""
    for state, color in (("", DIM), (":hover", ACCENT_HI)):
        path = folder / f"close{'-hover' if state else ''}.svg"
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" stroke="{color}" '
                        f'stroke-width="2.4" stroke-linecap="round">{PATHS["close"]}</svg>')
        rules += f'QTabBar::close-button{state} {{ image: url("{path.as_posix()}"); width:12px; height:12px; }}\n'
    return STYLE + rules


def placeholder_thumb(glyph, w=240, h=135):
    pm = QPixmap(w, h)
    pm.fill(QColor(LINE))
    painter = QPainter(pm)
    ic = pixmap(glyph, DIM, 40)
    painter.drawPixmap((w - 40) // 2, (h - 40) // 2, ic)
    painter.end()
    return pm
