from pathlib import Path

import yaml

from server.domain import DeejaySettings

DEFAULT_PATH = "$albumartist/$album%aunique{}/$track $title"
AUDIO_FORMATS = ("original", "mp3", "m4a", "opus", "flac", "wav")
AUDIO_FORMAT_LABELS = {
    "original": "Original (sem converter)",
    "mp3": "MP3",
    "m4a": "M4A (AAC)",
    "opus": "Opus",
    "flac": "FLAC",
    "wav": "WAV",
}


def default_beets_text(music: Path, beets: Path) -> str:
    return f"""directory: {music}
library: {beets / "library.db"}

paths:
  default: {DEFAULT_PATH}
  singleton: $albumartist/Singles/$title
  comp: {DEFAULT_PATH}

import:
  copy: no
  move: yes
  write: yes
  duplicate_action: skip
  incremental: yes

plugins: []

match:
  strong_rec_thresh: 0.04
  medium_rec_thresh: 0.25
  preferred:
    media: ['Digital Media|File', 'CD']
    original_year: yes
"""


def default_deejay_text() -> str:
    return """ytdlp_proxy: ""
prefer_albums: true
ban_compilations: false
search_concurrency: 1
audio_format: original
"""


def checked_audio_format(value) -> str:
    if not isinstance(value, str) or value not in AUDIO_FORMATS:
        raise ValueError("Formato de áudio inválido.")
    return value


def checked_search_concurrency(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Buscas simultâneas deve ser 1 ou 2.")
    if value < 1:
        return 1
    if value > 2:
        return 2
    return value


def ensure_config_files(music: Path, beets: Path) -> None:
    beets.mkdir(parents=True, exist_ok=True)
    config = beets / "config.yaml"
    deejay = beets / "deejay.yaml"
    if not config.exists():
        config.write_text(default_beets_text(music, beets))
    if not deejay.exists():
        deejay.write_text(default_deejay_text())


def load_deejay(beets: Path) -> DeejaySettings:
    data = yaml.safe_load((beets / "deejay.yaml").read_text()) or {}
    try:
        concurrency = checked_search_concurrency(data.get("search_concurrency", 1))
    except ValueError:
        concurrency = 1
    try:
        audio_format = checked_audio_format(data.get("audio_format", "original"))
    except ValueError:
        audio_format = "original"
    return DeejaySettings(
        ytdlp_proxy=str(data.get("ytdlp_proxy") or ""),
        prefer_albums=bool(data.get("prefer_albums", True)),
        ban_compilations=bool(data.get("ban_compilations", False)),
        search_concurrency=concurrency,
        audio_format=audio_format,
    )


def save_deejay(beets: Path, settings: DeejaySettings) -> None:
    payload = {
        "ytdlp_proxy": settings.ytdlp_proxy,
        "prefer_albums": settings.prefer_albums,
        "ban_compilations": settings.ban_compilations,
        "search_concurrency": checked_search_concurrency(settings.search_concurrency),
        "audio_format": checked_audio_format(settings.audio_format),
    }
    (beets / "deejay.yaml").write_text(yaml.safe_dump(payload, sort_keys=False))


def load_beets_text(beets: Path) -> str:
    return (beets / "config.yaml").read_text()


def apply_form(text: str, form: dict) -> str:
    data = yaml.safe_load(text) or {}
    data.setdefault("paths", {})
    data.setdefault("import", {})
    data.setdefault("match", {})
    paths = form.get("paths") or {}
    for key in ("default", "singleton", "comp"):
        if key in paths:
            data["paths"][key] = paths[key]
    if "duplicate_action" in form:
        data["import"]["duplicate_action"] = form["duplicate_action"]
    if "write" in form:
        data["import"]["write"] = form["write"]
    if "strong_rec_thresh" in form:
        data["match"]["strong_rec_thresh"] = form["strong_rec_thresh"]
    if "medium_rec_thresh" in form:
        data["match"]["medium_rec_thresh"] = form["medium_rec_thresh"]
    if "plugins" in form:
        data["plugins"] = form["plugins"]
    return yaml.safe_dump(data, sort_keys=False)


def save_beets_text(beets: Path, text: str) -> None:
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError("invalid yaml") from exc
    if not isinstance(parsed, dict):
        raise ValueError("invalid yaml")
    (beets / "config.yaml").write_text(text)
