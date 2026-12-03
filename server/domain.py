from dataclasses import dataclass


@dataclass(frozen=True)
class DeejaySettings:
    ytdlp_proxy: str
    prefer_albums: bool
    ban_compilations: bool
    search_concurrency: int = 1
    audio_format: str = "original"


@dataclass(frozen=True)
class Release:
    mbid: str
    artist: str
    title: str
    year: str
    primary_type: str
    secondary_types: tuple[str, ...]
    track_count: int
    matched_track: str | None = None
    already_cataloged: bool = False
    status: str = ""
    date: str = ""


@dataclass(frozen=True)
class Track:
    recording_id: str
    position: int
    title: str
    artist: str
    length_seconds: float | None


@dataclass(frozen=True)
class Candidate:
    video_id: str
    url: str
    title: str
    channel: str
    duration: float | None
    confidence: int
