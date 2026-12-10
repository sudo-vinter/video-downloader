# Contributing

## Reporting a bug
Open an issue with the app version, your distribution and desktop, the steps, and what you expected.
Do not post links to infringing material.

## Development
Build once with `./packaging/build.sh`, then use `./run.sh`.

```sh
python tests/test_units.py                    # no GUI
python tests/test_core.py                     # downloads against a local server
. .deps/env.sh && .venv/bin/python tests/test_ui.py   # real embedded browser, offscreen
```

## Pull requests
- One topic per pull request.
- Code, comments and UI text in English.
- Add or extend a test for the behaviour you change.
- No DRM circumvention and no site-specific code taken from other apps.
