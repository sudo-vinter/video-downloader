"""Turn page titles into tidy file names."""
import re
from urllib.parse import parse_qs, urlsplit

_PREFIX = re.compile(r"^\s*(watch|download|stream)\s+", re.I)
_NOISE = re.compile(r"(\s+(english (sub|dub)(bed)?|online( (for )?free)?|free online|full hd|in hd))+(?=\s*$|\s+[|·•—–-]\s)", re.I)
_SPLIT = re.compile(r"\s+[|·•—–-]\s+")
_EPISODE_IN_TITLE = re.compile(r"\b(episode|ep\.?|e)\s*\d+|\bS\d+\s*E\d+", re.I)


def _is_site_name(part, url):
    """Does this piece of the title only repeat the name of the website?"""
    labels = (urlsplit(url).hostname or "").lower().split(".")
    compact = re.sub(r"[^a-z0-9]", "", part.lower())
    return bool(compact) and any(len(x) > 2 and x != "www" and (x in compact and len(compact) <= len(x) + 6)
                                 for x in labels[:-1])


def episode_from_url(url):
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    for key in ("ep", "episode"):
        value = query.get(key, [""])[0]
        if value.isdigit() and int(value) < 5000:
            return int(value)
    match = re.search(r"(?<![a-z])(?:episode|ep)[-_/ ]?(\d{1,4})(?!\d)", parts.path, re.I)
    return int(match[1]) if match else None


def clean_title(title, url):
    """'Watch Show · SiteName' on .../show?ep=3 becomes 'Show - Episode 03'."""
    pieces = [p for p in _SPLIT.split(title or "") if p.strip()]
    while len(pieces) > 1 and _is_site_name(pieces[-1], url):
        pieces.pop()
    while len(pieces) > 1 and _is_site_name(pieces[0], url):
        pieces.pop(0)
    out = _NOISE.sub("", _PREFIX.sub("", " - ".join(pieces))).strip(" -|·")
    if not out:
        return (title or "").strip()
    number = episode_from_url(url)
    if number is not None and not _EPISODE_IN_TITLE.search(out):
        out = f"{out} - Episode {number:02}"
    return out
