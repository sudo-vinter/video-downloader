#!/usr/bin/env bash
# Run from source (after the first ./packaging/build.sh)
cd "$(dirname "$0")" && . .deps/env.sh && exec .venv/bin/python -m videodownloader "$@"
