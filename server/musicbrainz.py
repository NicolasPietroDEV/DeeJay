import time

from server.domain import DeejaySettings, Release, Track
from server.listing import order_releases, visible_releases

_LAST = 0.0


def _throttle():
    global _LAST
    wait = 1.0 - (time.monotonic() - _LAST)
    if wait > 0:
        time.sleep(wait)
    _LAST = time.monotonic()


def _release(raw: dict, matched_track: str | None = None) -> Release:
    credit = raw.get("artist-credit") or [{}]
    date = str(raw.get("date") or "")
    return Release(
        mbid=raw["id"],
        artist=credit[0].get("name") or "Unknown",
        title=raw.get("title") or "",
        year=date[:4],
        primary_type=str(raw.get("primary-type") or "album").lower(),
        secondary_types=tuple(raw.get("secondary-types") or ()),
        track_count=int(raw.get("track-count") or 0),
        matched_track=matched_track,
    )


def search_releases(query: str, get_json, settings: DeejaySettings):
    _throttle()
    releases = get_json("https://musicbrainz.org/ws/2/release", {"query": query, "fmt": "json", "limit": 10})
    _throttle()
    recordings = get_json("https://musicbrainz.org/ws/2/recording", {"query": query, "fmt": "json", "limit": 10})
    found: dict[str, Release] = {}
    for raw in releases.get("releases") or []:
        found[raw["id"]] = _release(raw)
    for recording in recordings.get("recordings") or []:
        for raw in recording.get("releases") or []:
            current = found.get(raw["id"])
            track = recording.get("title")
            if current is None:
                found[raw["id"]] = _release(raw, track)
            elif current.matched_track is None:
                found[raw["id"]] = Release(**{**current.__dict__, "matched_track": track})
    ordered = order_releases(list(found.values()), settings.prefer_albums)[:10]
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
