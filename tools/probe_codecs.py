"""Prints whether the embedded browser claims H.264/AAC support, without the app's own workaround."""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
page = QWebEnginePage()
page.setHtml("<title>x</title>")
JS = """[MediaSource.isTypeSupported('video/mp4; codecs="avc1.64001f,mp4a.40.2"'),
         document.createElement('video').canPlayType('video/mp4; codecs="avc1.64001f"'),
         document.createElement('audio').canPlayType('audio/mp4; codecs="mp4a.40.2"')].join(' | ')"""


def ask():
    page.runJavaScript(JS, 0, lambda r: (print("CODECS", r, flush=True), app.quit()))


page.loadFinished.connect(lambda ok: QTimer.singleShot(500, ask))
QTimer.singleShot(60000, app.quit)
app.exec()
