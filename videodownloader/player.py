"""Video player (libmpv) with a video enhancer (upscaling shaders) on the GPU."""
import ctypes.util, locale, os, sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QKeySequence, QOpenGLContext, QShortcut
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QFileDialog, QSizePolicy, QSlider, QToolTip, QVBoxLayout, QWidget)

from . import core, ui
from .resources import SHADERS

HIDE_AFTER = 3000   # ms without mouse movement
WHEEL_STEP = 5      # seconds per wheel notch
PRESETS = ["Mode A", "Mode B", "Mode C", "Mode A+A", "Mode B+B", "Mode C+A"]
LINES = {"Off": [], "Thin lines": ["Thin_HQ"], "Darken lines": ["Darken_HQ"], "Both": ["Darken_HQ", "Thin_HQ"]}
# size of the first network, size of the second
SIZES = {"S": ("S", "S"), "M": ("M", "S"), "L": ("L", "M"), "VL": ("VL", "M"), "UL": ("UL", "L")}
DEFAULTS = {"on": False, "preset": "Mode A", "lines": "Off", "size": "VL"}


def shader_chain(preset, lines, size):
    """Shader order from the instructions of the bundled shaders (see THIRD_PARTY.md)."""
    a, b = SIZES[size]
    restore = lambda s: f"Restore_CNN_{s}"
    soft = lambda s: f"Restore_CNN_Soft_{s}"
    up = lambda s: f"Upscale_CNN_x2_{s}"
    down = ["AutoDownscalePre_x2", "AutoDownscalePre_x4"]
    denoise = f"Upscale_Denoise_CNN_x2_{a}"
    chain = {
        "Mode A": [restore(a), up(a), *down, up(b)],
        "Mode B": [soft(a), up(a), *down, up(b)],
        "Mode C": [denoise, *down, up(b)],
        "Mode A+A": [restore(a), up(a), restore(b), *down, up(b)],
        "Mode B+B": [soft(a), up(a), *down, soft(b), up(b)],
        "Mode C+A": [denoise, *down, restore(b), up(b)],
    }[preset]
    return [str(SHADERS / f"Anime4K_{n}.glsl") for n in ["Clamp_Highlights", *chain, *LINES[lines]]]


def load_mpv():
    """In the packaged app find_library cannot see the bundled libmpv, so point at it."""
    if sys.platform == "win32":  # python-mpv searches PATH for the DLL
        os.environ["PATH"] = getattr(sys, "_MEIPASS", str(Path.cwd())) + os.pathsep + os.environ["PATH"]
    bundled = Path(getattr(sys, "_MEIPASS", "/app/lib")) / "libmpv.so.2"  # AppImage, or Flatpak
    original = ctypes.util.find_library
    if bundled.is_file():
        ctypes.util.find_library = lambda name: str(bundled) if name == "mpv" else original(name)
    try:
        import mpv
    finally:
        ctypes.util.find_library = original
    return mpv


COLORS = {"White": "#FFFFFF", "Yellow": "#FFE34D", "Green": "#7CFC8A", "Cyan": "#6FE7FF", "Pink": "#FF9ACB"}
FONTS = ["sans-serif", "serif", "monospace",
         *(["Arial", "Segoe UI", "Verdana"] if sys.platform == "win32" else ["Noto Sans", "DejaVu Sans", "Liberation Serif"])]
STYLE_DEFAULTS = {"size": 46, "color": "White", "outline": 3, "background": 0, "position": 100,
                  "bold": False, "font": "sans-serif", "force": False}


def sub_options(style):
    """Our subtitle settings as mpv properties."""
    box = style["background"] > 0
    return {
        "sub-font": style["font"], "sub-font-size": style["size"], "sub-bold": style["bold"],
        "sub-color": COLORS[style["color"]], "sub-pos": style["position"],
        "sub-border-style": "background-box" if box else "outline-and-shadow",
        "sub-outline-size": style["outline"], "sub-outline-color": "#000000",
        "sub-back-color": f"#{round(style['background'] * 2.55):02X}000000",
        "sub-shadow-offset": 4 if box else 0,
        # styled (ASS) subtitles keep their own look unless the user asks otherwise
        "sub-ass-override": "force" if style["force"] else "scale",
    }


def clock(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


class SeekBar(QSlider):
    """Timeline: click jumps there, dragging scrubs, hovering shows the time."""
    seek = Signal(float, bool)   # percent, exact

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setRange(0, 10000)
        self.setFixedHeight(24)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.duration = 0

    def fraction(self, event):
        return min(1.0, max(0.0, (event.position().x() - 6) / max(1, self.width() - 12)))

    def jump(self, event, exact):
        f = self.fraction(event)
        self.setValue(round(f * self.maximum()))
        self.seek.emit(f * 100, exact)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self.jump(event, False)

    def mouseMoveEvent(self, event):
        if self.duration:
            at = self.mapToGlobal(QPoint(int(event.position().x()) - 24, -34))
            QToolTip.showText(at, clock(self.fraction(event) * self.duration), self)
        if self.isSliderDown():
            self.jump(event, False)   # keyframes only: stays smooth

    def mouseReleaseEvent(self, event):
        if self.isSliderDown():
            self.jump(event, True)
            self.setSliderDown(False)


class VideoWidget(QOpenGLWidget):
    frame = Signal()

    def __init__(self, mpv_module, player):
        super().__init__()
        self.mpv, self.player, self.ctx = mpv_module, player, None
        self.frame.connect(self.update, Qt.QueuedConnection)

        def address(_, name):
            gl = QOpenGLContext.currentContext()
            return int(gl.getProcAddress(QByteArray(name))) if gl else 0
        self.address = mpv_module.MpvGlGetProcAddressFn(address)
        self.on_ready = None

    def initializeGL(self):
        self.ctx = self.mpv.MpvRenderContext(self.player, "opengl",
                                             opengl_init_params={"get_proc_address": self.address})
        self.ctx.update_cb = self.frame.emit
        if self.on_ready:
            QTimer.singleShot(0, self.on_ready)

    def paintGL(self):
        if self.ctx:
            r = self.devicePixelRatioF()
            self.ctx.render(flip_y=True, opengl_fbo={"fbo": self.defaultFramebufferObject(),
                                                     "w": int(self.width() * r), "h": int(self.height() * r)})

    def close_context(self):
        if self.ctx:
            self.makeCurrent()
            self.ctx.free()
            self.ctx = None
            self.doneCurrent()


class VideoPlayer(QDialog):
    def __init__(self, parent, db, path):
        super().__init__(parent)
        locale.setlocale(locale.LC_NUMERIC, "C")  # required by libmpv
        mpv = load_mpv()
        self.db = db
        self.cfg = {**DEFAULTS, **db.get("anime4k", {})}
        self.setWindowTitle(Path(path).stem)
        self.resize(1100, 640)
        # software decoding on purpose: with NVDEC the frames came out garbled inside this OpenGL widget,
        # also in copy-back mode. The enhancer still runs on the GPU.
        options = dict(vo="libmpv", hwdec="no", keep_open="yes", config=False,
                       load_scripts=False, input_default_bindings=False)
        try:
            self.mpv = mpv.MPV(**options, ytdl=False, osc=False)
        except AttributeError:  # an mpv built without Lua (the Flatpak) has neither option
            self.mpv = mpv.MPV(**options)
        self.video = VideoWidget(mpv, self.mpv)
        self.video.on_ready = self.start

        self.path = str(path)
        self.slider = SeekBar()
        self.slider.seek.connect(lambda percent, exact: self.command(
            "seek", percent, "absolute-percent+" + ("exact" if exact else "keyframes")))
        speed = QComboBox()
        speed.addItems(["0.5×", "1×", "1.25×", "1.5×", "2×"])
        speed.setCurrentIndex(1)
        speed.setFocusPolicy(Qt.NoFocus)
        speed.currentTextChanged.connect(lambda t: setattr(self.mpv, "speed", float(t[:-1])))
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setFixedWidth(70)
        self.volume.setFocusPolicy(Qt.NoFocus)
        self.volume.setValue(db.get("volume", 100))
        self.volume.valueChanged.connect(self.set_volume)
        self.mpv.volume = self.volume.value()
        self.clock = QLabel("0:00")
        self.panel = self.make_panel()
        self.panel.hide()
        self.style_cfg = {**STYLE_DEFAULTS, **db.get("sub_style", {})}
        self.sub_panel = self.make_sub_panel()
        self.sub_panel.hide()
        self.play_btn = ui.tool("pause", self.toggle, "Play / pause (Space)", 24)
        self.mute_btn = ui.tool("volume", self.mute, "Mute (M)")
        enhance = ui.button("Enhance", lambda: self.toggle_panel(self.panel), tip="Video enhancer", glyph="sparkle")
        subs_btn = ui.button("CC", lambda: self.toggle_panel(self.sub_panel), tip="Subtitles")
        subs_btn.setFocusPolicy(Qt.NoFocus)
        enhance.setMinimumWidth(enhance.sizeHint().width() + 10)
        enhance.setFocusPolicy(Qt.NoFocus)

        self.controls = QWidget(self.video, objectName="overlay")
        self.controls.setAttribute(Qt.WA_StyledBackground)
        self.controls.setStyleSheet(
            "QWidget { background: transparent; }"
            "#overlay { background: rgba(12, 13, 17, 215); }"
            f"QComboBox {{ background: {ui.CARD}; }} QPushButton {{ background: {ui.CARD}; }}")
        column = QVBoxLayout(self.controls)
        column.setContentsMargins(14, 6, 14, 10)
        column.setSpacing(6)
        column.addWidget(self.slider)
        bar = ui.row(self.play_btn, ui.tool("rewind", lambda: self.jump(-10), "Back 10 s"),
                     ui.tool("skip", lambda: self.jump(10), "Forward 10 s"), self.clock, None,
                     self.mute_btn, self.volume, speed, subs_btn, enhance, ui.tool("full", self.full, "Fullscreen (F)"))
        for child in bar.findChildren(QWidget):
            child.setFocusPolicy(Qt.NoFocus)
        column.addWidget(bar)

        top = QHBoxLayout()
        top.setSpacing(0)
        top.addWidget(self.video, 1)
        top.addWidget(self.panel)
        top.addWidget(self.sub_panel)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addLayout(top, 1)
        self.video.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.video.setMouseTracking(True)
        self.video.installEventFilter(self)
        panels = [self.controls, self.panel, self.sub_panel]
        for child in [w for p in panels for w in (p, *p.findChildren(QWidget))]:
            child.setMouseTracking(True)
            child.installEventFilter(self)
        self.open_panel = None
        for key, fn in ((Qt.Key_Space, self.toggle), (Qt.Key_F, self.full), (Qt.Key_M, self.mute),
                        (Qt.Key_H, self.toggle_controls), (Qt.Key_V, self.toggle_subs),
                        (Qt.Key_Left, lambda: self.jump(-5)),
                        (Qt.Key_Right, lambda: self.jump(5)),
                        (Qt.Key_Up, lambda: self.volume.setValue(self.volume.value() + 5)),
                        (Qt.Key_Down, lambda: self.volume.setValue(self.volume.value() - 5))):
            QShortcut(QKeySequence(key), self, fn)
        self.idle = QTimer(self, singleShot=True)
        self.idle.timeout.connect(self.hide_controls)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(300)
        self.idle.start(HIDE_AFTER)

    def start(self):
        """Resume where the video was left."""
        self.apply()
        at = self.db.get("positions", {}).get(self.path, 0)
        for name, value in sub_options(self.style_cfg).items():
            self.mpv[name] = value
        # subtitle files saved next to the video
        self.mpv["sub-files"] = [str(p) for p in core.sidecars(self.path)]
        self.mpv.loadfile(self.path, start=str(int(at)) if at else "none")

    def set_volume(self, value):
        self.mpv.volume = value
        self.mpv.mute = False
        self.db.set("volume", value)
        self.mute_btn.setIcon(ui.icon("volume" if value else "mute"))

    def mute(self):
        self.mpv.mute = not self.mpv.mute
        self.mute_btn.setIcon(ui.icon("mute" if self.mpv.mute else "volume"))

    def jump(self, seconds):
        self.command("seek", seconds, "relative+exact")
        self.show_controls()
        QTimer.singleShot(60, self.tick)

    def busy(self):
        """Never hide while the user is using the controls."""
        return (self.slider.isSliderDown() or self.controls.underMouse() or self.panel.underMouse()
                or self.sub_panel.underMouse()
                or QApplication.activePopupWidget() is not None)

    def hide_controls(self):
        if self.busy():
            self.idle.start(HIDE_AFTER)
            return
        self.controls.hide()
        self.panel.hide()
        self.sub_panel.hide()
        self.lift_subs()
        QToolTip.hideText()
        self.video.setCursor(Qt.BlankCursor)

    def show_controls(self):
        self.controls.show()
        for p in (self.panel, self.sub_panel):
            p.setVisible(p is self.open_panel)
        self.lift_subs()
        self.video.unsetCursor()
        self.idle.start(HIDE_AFTER)

    def toggle_controls(self):
        if self.controls.isVisible():
            self.idle.stop()
            self.controls.hide()
            self.panel.hide()
            self.sub_panel.hide()
            self.lift_subs()
            self.video.setCursor(Qt.BlankCursor)
        else:
            self.show_controls()

    def toggle_panel(self, panel):
        self.open_panel = None if self.open_panel is panel else panel
        self.show_controls()

    def place_controls(self):
        height = self.controls.sizeHint().height()
        self.controls.setGeometry(0, self.video.height() - height, self.video.width(), height)
        self.lift_subs()

    def lift_subs(self):
        """Keep subtitles above the control bar while it is shown."""
        position = self.style_cfg["position"]
        if not self.controls.isHidden() and self.video.height():
            position = min(position, int(100 - 100 * self.controls.height() / self.video.height()))
        self.mpv["sub-pos"] = position

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.MouseMove:
            # a still mouse can still send events when widgets appear or disappear under it
            at = event.globalPosition().toPoint()
            if at != getattr(self, "mouse_at", None):
                self.mouse_at = at
                self.show_controls()
        elif obj is self.video:
            if kind == QEvent.Resize:
                self.place_controls()
            elif kind == QEvent.MouseButtonDblClick and event.position().y() < self.controls.y():
                self.full()
            elif kind == QEvent.Wheel and event.angleDelta().y():
                # wheel up goes forward; fine-grained touchpads add up proportionally
                self.jump(event.angleDelta().y() / 120 * WHEEL_STEP)
                return True
        return False

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.isFullScreen():
            return self.full()
        super().keyPressEvent(e)

    def make_sub_panel(self):
        panel = QWidget()
        panel.setFixedWidth(290)
        lay = QVBoxLayout(panel)
        title = QLabel("Subtitles")
        title.setObjectName("h2")
        self.tracks = QComboBox()
        self.tracks.activated.connect(lambda i: setattr(self.mpv, "sid", self.tracks.itemData(i)))
        self.track_ids = None
        form = QFormLayout()
        form.addRow("Track", self.tracks)

        def slider(key, label, low, high):
            s = QSlider(Qt.Horizontal)
            s.setRange(low, high)
            s.setValue(self.style_cfg[key])
            s.valueChanged.connect(lambda v: self.set_style(key, v))
            form.addRow(label, s)
            self.style_widgets[key] = (s.setValue, s)

        def combo(key, label, items):
            c = QComboBox()
            c.addItems(items)
            c.setCurrentText(self.style_cfg[key])
            c.currentTextChanged.connect(lambda v: self.set_style(key, v))
            form.addRow(label, c)
            self.style_widgets[key] = (c.setCurrentText, c)

        def check(key, label):
            c = QCheckBox(label)
            c.setChecked(self.style_cfg[key])
            c.toggled.connect(lambda v: self.set_style(key, v))
            form.addRow(c)
            self.style_widgets[key] = (c.setChecked, c)

        self.style_widgets = {}
        slider("size", "Size", 20, 90)
        combo("color", "Color", list(COLORS))
        combo("font", "Font", FONTS)
        slider("outline", "Outline", 0, 8)
        slider("background", "Background", 0, 100)
        slider("position", "Height", 20, 100)
        check("bold", "Bold")
        check("force", "Restyle styled (ASS) subtitles too")

        self.delay_label = QLabel("0.0 s")
        form.addRow("Delay", ui.row(ui.button("−0.1", lambda: self.delay(-0.1)), self.delay_label,
                                    ui.button("+0.1", lambda: self.delay(0.1))))
        lay.addWidget(title)
        lay.addLayout(form)
        lay.addWidget(ui.button("Load subtitle file…", self.load_subtitle))
        lay.addWidget(ui.button("Reset look", self.reset_style))
        note = QLabel("Press V to show or hide. Text that is part of the picture cannot be changed.")
        note.setWordWrap(True)
        note.setObjectName("dim")
        lay.addWidget(note)
        lay.addStretch()
        for child in panel.findChildren(QWidget):
            child.setFocusPolicy(Qt.NoFocus)
        return panel

    def set_style(self, key, value):
        self.style_cfg[key] = value
        self.apply_style()

    def apply_style(self):
        self.db.set("sub_style", self.style_cfg)
        for name, v in sub_options(self.style_cfg).items():
            self.mpv[name] = v
        self.lift_subs()

    def reset_style(self):
        for key, (setter, widget) in self.style_widgets.items():
            widget.blockSignals(True)
            setter(STYLE_DEFAULTS[key])
            widget.blockSignals(False)
        self.style_cfg = dict(STYLE_DEFAULTS)
        self.apply_style()

    def delay(self, step):
        self.mpv.sub_delay = round((self.mpv.sub_delay or 0) + step, 1)
        self.delay_label.setText(f"{self.mpv.sub_delay:+.1f} s")

    def toggle_subs(self):
        self.mpv.sub_visibility = not self.mpv.sub_visibility

    def load_subtitle(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load subtitle file", str(Path(self.path).parent),
                                              "Subtitles (*.srt *.vtt *.ass *.ssa *.ttml)")
        if path:
            self.command("sub-add", path, "select")

    def refresh_tracks(self):
        subs = [t for t in (self.mpv.track_list or []) if t.get("type") == "sub"]
        state = ([t["id"] for t in subs], self.mpv.sid)
        if state == self.track_ids:
            return
        self.track_ids = state
        self.tracks.clear()
        self.tracks.addItem("Off" if subs else "No subtitles", "no")
        for t in subs:
            name = t.get("title") or t.get("lang") or f"Track {t['id']}"
            self.tracks.addItem(str(name)[-30:], t["id"])
            if t["id"] == self.mpv.sid:
                self.tracks.setCurrentIndex(self.tracks.count() - 1)

    def make_panel(self):
        panel = QWidget()
        panel.setFixedWidth(290)
        lay = QVBoxLayout(panel)
        title = QLabel("Video Enhancer")
        title.setObjectName("h2")
        self.enable = QCheckBox("Enhance the picture")
        self.enable.setChecked(self.cfg["on"])
        self.enable.toggled.connect(lambda v: self.change("on", v))
        about = QLabel("Upscales video and enhances detail during playback using your GPU. "
                       "Works best on animation; upscaling works when the video is shown larger than its own size.")
        about.setWordWrap(True)
        form = QFormLayout()
        self.combos = {}
        for key, label, items in (("preset", "Preset", PRESETS), ("lines", "Line effects", list(LINES)),
                                  ("size", "Performance", list(SIZES))):
            box = QComboBox()
            box.addItems(items)
            box.setCurrentText(self.cfg[key])
            box.currentTextChanged.connect(lambda v, k=key: self.change(k, v))
            self.combos[key] = box
            form.addRow(label, box)
        hint = QLabel("Performance: S is fastest, UL is sharpest and heaviest.")
        hint.setWordWrap(True)
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        for w in (title, self.enable, about, hint):
            lay.addWidget(w)
        lay.addLayout(form)
        lay.addWidget(self.stats)
        lay.addStretch()
        return panel

    def change(self, key, value):
        self.cfg[key] = value
        self.db.set("anime4k", self.cfg)
        self.apply()

    def apply(self):
        c = self.cfg
        chain = shader_chain(c["preset"], c["lines"], c["size"]) if c["on"] else []
        self.mpv.command("change-list", "glsl-shaders", "set", ":".join(chain))

    def command(self, *args):
        try:
            self.mpv.command(*args)
        except SystemError:  # nothing is loaded yet
            pass

    def toggle(self):
        if self.mpv.eof_reached:
            self.command("seek", 0, "absolute")
            self.mpv.pause = False
        else:
            self.mpv.pause = not self.mpv.pause

    def full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()
        self.show_controls()

    def tick(self):
        self.refresh_tracks()
        pos, total = self.mpv.time_pos or 0, self.mpv.duration or 0
        if total and not self.slider.isSliderDown():
            self.slider.setValue(int(pos / total * self.slider.maximum()))
        self.slider.duration = total
        self.clock.setText(f"{clock(pos)} / {clock(total)}")
        stopped = bool(self.mpv.pause or self.mpv.eof_reached)
        if stopped != getattr(self, "stopped", None):
            self.stopped = stopped
            self.play_btn.setIcon(ui.icon("play" if stopped else "pause"))
        if self.panel.isVisible() and self.mpv.width:
            r = self.video.devicePixelRatioF()
            dropped = (self.mpv.frame_drop_count or 0) + (self.mpv.decoder_frame_drop_count or 0)
            self.stats.setText(f"{'On' if self.cfg['on'] else 'Off'} · video {self.mpv.width}×{self.mpv.height}, "
                               f"shown at {int(self.video.width() * r)}×{int(self.video.height() * r)}\n"
                               f"Dropped frames: {dropped}")

    def remember(self):
        pos, total = self.mpv.time_pos or 0, self.mpv.duration or 0
        positions = self.db.get("positions", {})
        positions.pop(self.path, None)
        if total > 60 and 10 < pos < total * 0.95:
            positions[self.path] = pos
        self.db.set("positions", dict(list(positions.items())[-200:]))

    def done(self, result):
        self.timer.stop()
        self.idle.stop()
        self.remember()
        self.video.close_context()
        self.mpv.terminate()
        super().done(result)
