import re
import threading
import time

from server.domain import DeejaySettings, Release, Track
from server.listing import order_releases, visible_releases

_LAST = 0.0
_SLOT = threading.Lock()


def _throttle():
    global _LAST
    with _SLOT:
        wait = 1.5 - (time.monotonic() - _LAST)
        if wait > 0:
            time.sleep(wait)
        _LAST = time.monotonic()


def _label(value: str) -> str:
    return " ".join(value.casefold().split())


def _same(left: str, right: str) -> bool:
    return _label(left) == _label(right)


def _plain_query(value: str) -> str:
    terms = []
    for term in value.split():
        cleaned = re.sub(r'[()\[\]{}^"~*?:\\!]', "", term).strip("+-")
        if cleaned and cleaned.upper() not in {"AND", "OR", "NOT"}:
            terms.append(cleaned)
    return " AND ".join(terms) if len(terms) > 1 else value.strip()


def _quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _clause(field: str, value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    return f"{field}:{_quote(text)}"


def _and(*parts: str) -> str:
    return " AND ".join(part for part in parts if part)


def _types(raw: dict) -> tuple[str, tuple[str, ...]]:
    group = raw.get("release-group") or {}
    primary = raw.get("primary-type") or group.get("primary-type") or "album"
    secondary = raw.get("secondary-types")
    if secondary is None:
        secondary = group.get("secondary-types") or ()
    return str(primary).lower(), tuple(str(item) for item in secondary)


def _release(raw: dict, matched_track: str | None = None) -> Release:
    credit = raw.get("artist-credit") or [{}]
    date = str(raw.get("date") or "")
    primary, secondary = _types(raw)
    return Release(
        mbid=raw["id"],
        artist=credit[0].get("name") or "Unknown",
        title=raw.get("title") or "",
        year=date[:4],
        primary_type=primary,
        secondary_types=secondary,
        track_count=int(raw.get("track-count") or 0),
        matched_track=matched_track,
        status=str(raw.get("status") or ""),
        date=date,
    )


def _release_score(raw: dict, artist: str, album: str) -> int:
    primary, secondary = _types(raw)
    types = {primary, *(item.lower() for item in secondary)}
    credit = ((raw.get("artist-credit") or [{}])[0].get("name") or "")
    title = raw.get("title") or ""
    score = 0
    if album and _same(title, album):
        score += 8
    elif album and album.casefold() in title.casefold():
        score += 3
    if artist and _same(credit, artist):
        score += 4
    if str(raw.get("status") or "").lower() == "official":
        score += 2
    if primary == "album":
        score += 1
    if "compilation" in types or _same(credit, "Various Artists"):
        score -= 5
    return score


def _remember(found: dict[str, Release], raw: dict, track: str | None) -> None:
    current = found.get(raw["id"])
    if current is None:
        found[raw["id"]] = _release(raw, track)
    elif track and current.matched_track is None:
        found[raw["id"]] = Release(**{**current.__dict__, "matched_track": track})


def _relevance(item: Release, terms: tuple[str, ...]) -> int:
    text = _label(f"{item.artist} {item.title}")
    hits = sum(1 for term in terms if term in text)
    score = hits * 10
    if terms and all(term in text for term in terms):
        score += 20
    if any(term == _label(item.artist) for term in terms):
        score += 8
    types = {item.primary_type.lower(), *(value.lower() for value in item.secondary_types)}
    if "compilation" in types or _label(item.artist) in {"", "unknown", "various artists"}:
        score -= 30
    if "live" in types:
        score -= 15
    if item.matched_track:
        track_text = _label(item.matched_track)
        score += 3 * sum(1 for term in terms if term in track_text)
    return score


def _edition_rank(item: Release) -> tuple:
    return (item.status != "Official", not item.date, item.date, -item.track_count)


def _keep_match(item: Release, matched: str | None) -> Release:
    if matched and not item.matched_track:
        return Release(**{**item.__dict__, "matched_track": matched})
    return item


def _dedupe(releases: list[Release]) -> list[Release]:
    grouped: dict[tuple[str, str], Release] = {}
    order: list[tuple[str, str]] = []
    for item in releases:
        key = (_label(item.artist), _label(item.title))
        current = grouped.get(key)
        if current is None:
            grouped[key] = item
            order.append(key)
            continue
        winner = item if _edition_rank(item) < _edition_rank(current) else current
        other = current if winner is item else item
        grouped[key] = _keep_match(winner, winner.matched_track or other.matched_track)
    return [grouped[key] for key in order]


def search_releases(
    query: str,
    get_json,
    settings: DeejaySettings,
    artist: str = "",
    track: str = "",
    album: str = "",
):
    artist = artist.strip()
    track = track.strip()
    album = album.strip()
    fielded = bool(artist or track or album)
    if fielded:
        release_query = _and(_clause("artist", artist), _clause("release", album))
        recording_query = _and(
            _clause("artist", artist),
            _clause("recording", track),
            _clause("release", album),
        ) if track else ""
    elif query.strip():
        release_query = recording_query = _plain_query(query)
    else:
        return [], False

    found: dict[str, Release] = {}

    def fetch_releases(text: str) -> None:
        _throttle()
        releases = get_json(
            "https://musicbrainz.org/ws/2/release",
            {"query": text, "fmt": "json", "limit": 25},
        )
        for raw in releases.get("releases") or []:
            _remember(found, raw, None)

    def fetch_recordings(text: str) -> str:
        _throttle()
        limit = 100 if not fielded and len(query.split()) > 1 else 25
        recordings = get_json(
            "https://musicbrainz.org/ws/2/recording",
            {"query": text, "fmt": "json", "limit": limit},
        )
        matched_title = ""
        for recording in recordings.get("recordings") or []:
            raws = list(recording.get("releases") or [])
            if fielded and raws:
                raws = [max(raws, key=lambda raw: _release_score(raw, artist, album))]
            title = recording.get("title") or ""
            if fielded and title and not matched_title:
                matched_title = title
            for raw in raws:
                _remember(found, raw, title)
        return matched_title

    failures: list[Exception] = []
    if fielded:
        if release_query:
            try:
                fetch_releases(release_query)
            except Exception as exc:
                failures.append(exc)
        if recording_query:
            try:
                matched_title = fetch_recordings(recording_query)
            except Exception as exc:
                failures.append(exc)
                matched_title = ""
            if matched_title and album:
                for mbid, item in list(found.items()):
                    if item.matched_track is None and _same(item.title, album):
                        found[mbid] = Release(**{**item.__dict__, "matched_track": matched_title})
    else:
        # The release search ranks albums and artists; recordings add track matches.
        try:
            fetch_releases(release_query)
        except Exception as exc:
            failures.append(exc)
        try:
            fetch_recordings(recording_query)
        except Exception as exc:
            failures.append(exc)
    if not found and failures:
        raise failures[-1]

    terms = tuple(dict.fromkeys(
        word
        for value in (query, artist, track, album)
        for word in _label(value).split()
    ))
    items = _dedupe(list(found.values()))
    items.sort(key=lambda item: _relevance(item, terms), reverse=True)
    ordered = order_releases(items, settings.prefer_albums)[:10]
    return visible_releases(ordered, settings.ban_compilations)


def release_detail(mbid: str, get_json) -> tuple[dict, list[Track]]:
    _throttle()
    payload = get_json(
        f"https://musicbrainz.org/ws/2/release/{mbid}",
        {"inc": "recordings+artist-credits", "fmt": "json"},
    )
    credit = (payload.get("artist-credit") or [{}])[0]
    header = {
        "title": payload.get("title") or "",
        "artist": credit.get("name") or "",
        "date": str(payload.get("date") or ""),
    }
    tracks = []
    for medium in payload.get("media") or []:
        for raw in medium.get("tracks") or []:
            recording = raw.get("recording") or {}
            length = recording.get("length")
            track_credit = (raw.get("artist-credit") or payload.get("artist-credit") or [{}])[0]
            tracks.append(Track(
                recording_id=recording.get("id") or "",
                position=int(raw.get("position") or len(tracks) + 1),
                title=raw.get("title") or recording.get("title") or "",
                artist=track_credit.get("name") or "",
                length_seconds=None if length is None else float(length) / 1000,
            ))
    return header, tracks


def release_tracks(mbid: str, get_json) -> list[Track]:
    return release_detail(mbid, get_json)[1]
