#!/bin/sh
export QTWEBENGINEPROCESS_PATH=/app/lib/libexec/QtWebEngineProcess
export QTWEBENGINE_RESOURCES_PATH=/app/resources
export QTWEBENGINE_LOCALES_PATH=/app/translations/qtwebengine_locales
export PYTHONPATH="/app/lib/video-downloader${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m videodownloader "$@"
