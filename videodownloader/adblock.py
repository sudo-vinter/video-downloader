"""A small host-based ad and pop-up blocker.

Not a replacement for a full content blocker: it stops the best known ad and pop-under
networks. Users can add hosts, one per line, in `blocklist.txt` in the app's data folder.
"""
from urllib.parse import urlsplit

from . import core
from .resources import DATA_DIR

_hosts = None
_SECOND_LEVEL = {"co", "com", "net", "org", "gov", "ac", "edu"}


def load():
    global _hosts
    _hosts = set()
    for path in (DATA_DIR / "blocklist.txt", core.DATA / "blocklist.txt"):
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                host = line.split("#")[0].strip().lower()
                if host:
                    _hosts.add(host)


def is_blocked(url):
    """True if the host, or a parent domain of it, is on the list."""
    if _hosts is None:
        load()
    labels = (urlsplit(url).hostname or "").lower().split(".")
    return any(".".join(labels[i:]) in _hosts for i in range(len(labels) - 1))


def site(url):
    """The registrable part of a host: www.example.co.uk -> example.co.uk"""
    labels = (urlsplit(url).hostname or "").lower().split(".")
    if len(labels) > 2 and labels[-2] in _SECOND_LEVEL and len(labels[-1]) == 2:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def same_site(a, b):
    return site(a) == site(b)
