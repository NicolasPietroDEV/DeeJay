from server.domain import Release


def already_in_library(lines: list[str], recording_id: str, artist: str, title: str) -> str | None:
    artist_key = " ".join(artist.lower().split())
    title_key = " ".join(title.lower().split())
    fallback = None
    for line in lines:
        parts = line.split("\t")
        if recording_id and parts[0] == f"mb_trackid:{recording_id}":
            return parts[-1]
        if len(parts) >= 3 and parts[0].lower() == artist_key and parts[1].lower() == title_key:
            fallback = parts[-1]
    return fallback


def mark_cataloged(releases: list[Release], album_ids: set[str]) -> list[Release]:
    return [
        Release(**{**item.__dict__, "already_cataloged": item.mbid in album_ids})
        for item in releases
    ]
