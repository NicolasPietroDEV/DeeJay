import os
import threading
from dataclasses import dataclass
from pathlib import Path

from mutagen import File as MutagenFile

AUDIO_SUFFIXES = {".flac", ".mp3", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".webm"}


def _first(value) -> str:
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return "" if value is None else str(value)


def _track_number(value) -> str:
    text = _first(value).strip()
    digits = ""
    for char in text:
        if char.isdigit():
            digits += char
        else:
            break
    return digits


def _from_path(path: Path) -> tuple[str, str, str]:
    title = path.stem
    album = path.parent.name
    artist = path.parent.parent.name if path.parent.parent != path.parent.parent.parent else ""
    if title[:2].isdigit() and title[2:3] in {" ", "-", "."}:
        title = title[2:].lstrip(" -.")
    return artist, album, title


@dataclass(frozen=True)
class AudioEntry:
    path: str
    artist: str
    album: str
    album_artist: str
    title: str
    track: str
    date: str
    recording_id: str
    album_id: str
    length: float | None

    @property
    def cover_url(self) -> str | None:
        if not self.album_id:
            return None
        return f"https://coverartarchive.org/release/{self.album_id}/front-250"

    def as_item(self) -> dict:
        return {
            "artist": self.artist,
            "album": self.album,
            "album_artist": self.album_artist,
            "title": self.title,
            "path": self.path,
            "track": self.track,
            "date": self.date,
            "album_id": self.album_id,
            "duration": self.length,
            "cover_url": self.cover_url,
        }


def read_audio(path: Path) -> AudioEntry | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    if not path.is_file() or path.suffix.lower() not in AUDIO_SUFFIXES or stat.st_size == 0:
        return None
    fallback_artist, fallback_album, fallback_title = _from_path(path)
    tags = None
    length = None
    try:
        audio = MutagenFile(path, easy=True)
    except Exception:
        audio = None
    if audio is not None:
        tags = audio.tags
        try:
            length = float(audio.info.length)
        except (AttributeError, TypeError, ValueError):
            length = None
    if tags is None:
        tags = {}

    def tag(*keys: str) -> str:
        for key in keys:
            value = _first(tags.get(key))
            if value.strip():
                return value.strip()
        return ""

    artist = tag("artist", "albumartist") or fallback_artist
    album = tag("album") or fallback_album
    album_artist = tag("albumartist") or artist
    title = tag("title") or fallback_title
    track = _track_number(tag("tracknumber"))
    return AudioEntry(
        path=str(path),
        artist=artist,
        album=album,
        album_artist=album_artist,
        title=title,
        track=track,
        date=tag("date", "year", "originaldate")[:4],
        recording_id=tag("musicbrainz_trackid", "mb_trackid"),
        album_id=tag("musicbrainz_albumid", "mb_albumid"),
        length=length,
    )


class LibraryIndex:
    """Incremental view of the audio files under MUSIC_DIR.

    The folder is the source of truth, so files copied by hand appear without a
    beets import. A file is only re-read when its mtime or size changes.
    """

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[str, tuple[tuple[int, int], AudioEntry | None]] = {}
        self._entries: list[AudioEntry] = []
        self._lock = threading.Lock()

    def _scan(self) -> list[AudioEntry]:
        entries: list[AudioEntry] = []
        seen: set[str] = set()
        for directory, folders, files in os.walk(self.root):
            folders[:] = sorted(name for name in folders if not name.startswith("."))
            for name in sorted(files):
                if name.startswith(".") or Path(name).suffix.lower() not in AUDIO_SUFFIXES:
                    continue
                path = str(Path(directory) / name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                seen.add(path)
                key = (stat.st_mtime_ns, stat.st_size)
                cached = self._cache.get(path)
                if cached is not None and cached[0] == key:
                    entry = cached[1]
                else:
                    entry = read_audio(Path(path))
                    self._cache[path] = (key, entry)
                if entry is not None:
                    entries.append(entry)
        for path in list(self._cache):
            if path not in seen:
                del self._cache[path]
        entries.sort(key=lambda item: (item.album_artist.casefold(), item.album.casefold(), item.track, item.title.casefold()))
        return entries

    def entries(self) -> list[AudioEntry]:
        with self._lock:
            self._entries = self._scan()
            return list(self._entries)

    def lines(self) -> list[str]:
        return [
            f"{item.artist}\t{item.album}\t{item.title}\t{item.path}"
            for item in self.entries()
        ]

    def mark_lines(self) -> list[str]:
        lines = []
        for item in self.entries():
            if item.recording_id:
                lines.append(f"mb_trackid:{item.recording_id}\t{item.artist}\t{item.title}\t{item.path}")
            lines.append(f"{item.artist}\t{item.title}\t{item.path}")
        return lines

    def album_ids(self) -> set[str]:
        return {item.album_id for item in self.entries() if item.album_id}

    def items(self, query: str = "") -> list[dict]:
        needle = " ".join(query.casefold().split())
        items = []
        for item in self.entries():
            data = item.as_item()
            if needle and needle not in " ".join(str(value) for value in data.values() if value).casefold():
                continue
            items.append(data)
        return items
