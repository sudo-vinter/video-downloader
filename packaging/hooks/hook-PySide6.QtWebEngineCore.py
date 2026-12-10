# Replaces PyInstaller's hook: the WebEngine files come from .deps/ and build.sh copies them itself.
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
