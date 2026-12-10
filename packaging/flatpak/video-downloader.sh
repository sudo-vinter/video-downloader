#!/bin/sh
# With the NVIDIA driver Qt WebEngine wrongly decides that GBM is unavailable inside the sandbox
# and falls back to a path that shows black pages and freezes.
if [ -e /proc/driver/nvidia/version ]; then
    export QTWEBENGINE_FORCE_USE_GBM="${QTWEBENGINE_FORCE_USE_GBM:-1}"
fi
export QTWEBENGINEPROCESS_PATH=/app/lib/libexec/QtWebEngineProcess
export QTWEBENGINE_RESOURCES_PATH=/app/resources
export QTWEBENGINE_LOCALES_PATH=/app/translations/qtwebengine_locales
export PYTHONPATH="/app/lib/video-downloader${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m videodownloader "$@"
