"""Application start-up."""
import os, sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QSurfaceFormat
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtWidgets import QApplication

from . import core, ui, windows
from .player import VideoPlayer
from .resources import FLATPAK, ICON
from .window import Main


def main():
    if core.WINDOWS:
        windows.prepare()
        # the player (OpenGL) and the browser share one window
        QQuickWindow.setGraphicsApi(QSGRendererInterface.OpenGL)
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    # desktop OpenGL: the enhancer's larger shaders do not link on OpenGL ES
    gl = QSurfaceFormat()
    gl.setRenderableType(QSurfaceFormat.OpenGL)
    gl.setVersion(4, 6)
    gl.setProfile(QSurfaceFormat.CoreProfile)
    QSurfaceFormat.setDefaultFormat(gl)
    app = QApplication(sys.argv)
    app.setApplicationName("video-downloader")
    app.setDesktopFileName("io.github.sudo_vinter.VideoDownloader" if FLATPAK else "video-downloader")
    app.setWindowIcon(QIcon(str(ICON)))
    app.setStyle("Fusion")
    app.setStyleSheet(ui.stylesheet(core.DATA / "ui"))
    win = Main()
    win.show()
    scan = QTimer(win)
    scan.timeout.connect(lambda: win.view() and win.view().scan())
    scan.start(2000)
    if os.environ.get("VD_SMOKE"):  # checks the built program without clicking
        def smoke():
            print("SMOKE ffmpeg", Path(core.ffmpeg()).is_file(), "deno", bool(core.deno()), flush=True)
            win.grab().save(os.environ["VD_SMOKE"])

            def finish(result):
                print("SMOKE codecs", result, flush=True)
                if os.environ.get("VD_PLAY"):
                    p = VideoPlayer(win, win.db, os.environ["VD_PLAY"])
                    p.cfg["on"] = True
                    p.show()

                    def report():
                        print("SMOKE player position", p.mpv.time_pos, "shaders", len(p.mpv.glsl_shaders), flush=True)
                        p.grab().save(os.environ["VD_SMOKE"] + ".player.png")
                        p.done(0)
                        win.close()
                        app.quit()
                    QTimer.singleShot(4000, report)
                    return
                win.close()
                app.quit()
            win.view().page().runJavaScript(
                """'h264+aac=' + MediaSource.isTypeSupported('video/mp4; codecs="avc1.64001f,mp4a.40.2"')""", 0, finish)
        win.go(os.environ.get("VD_URL", ""))
        QTimer.singleShot(6000, smoke)
    sys.exit(app.exec())
