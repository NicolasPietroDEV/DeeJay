import re
from difflib import SequenceMatcher


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _title_score(left: str, right: str) -> float:
    return SequenceMatcher(None, _norm(left), _norm(right)).ratio()


def _artist_score(artist: str, title: str, channel: str) -> float:
    needle = _norm(artist)
    if not needle:
        return 0.0
    return 1.0 if needle in _norm(f"{title} {channel}") else 0.0


def _duration_score(expected: float | None, actual: float | None) -> float | None:
    if expected is None or actual is None or expected <= 0:
        return None
    delta = abs(expected - actual)
    if delta <= 2:
        return 1.0
    if delta >= 15:
        return 0.0
    return 1.0 - (delta - 2) / 13


def confidence(query_title, query_artist, query_duration, cand_title, cand_channel, cand_duration) -> int:
    title = _title_score(query_title, cand_title)
    artist = _artist_score(query_artist, cand_title, cand_channel)
    duration = _duration_score(query_duration, cand_duration)
    if duration is None:
        total = (title * 0.5 + artist * 0.2) / 0.7
    else:
        total = title * 0.5 + artist * 0.2 + duration * 0.3
    return round(total * 100)
