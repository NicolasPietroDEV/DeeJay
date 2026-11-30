import shutil
from pathlib import Path
from urllib.parse import quote_plus

import yaml


def yt_search_url(query: str) -> str:
    return f"https://music.youtube.com/search?q={quote_plus(query)}#songs"


def _proxy(args: list[str], proxy: str) -> list[str]:
    if proxy.strip():
        return ["--proxy", proxy.strip(), *args]
    return args


def js_runtime_args(which=shutil.which) -> list[str]:
    return ["--js-runtimes", "node"] if which("node") else []


def yt_search_args(query: str, proxy: str) -> list[str]:
    return ["yt-dlp", *_proxy(["-J", "--playlist-end", "5", yt_search_url(query)], proxy)]


def yt_download_args(
    url: str, output: Path, proxy: str, runtime=None, audio_format: str = "original"
) -> list[str]:
    flags = js_runtime_args() if runtime is None else runtime
    convert = [] if audio_format in ("", "original") else ["--audio-format", audio_format]
    return ["yt-dlp", *_proxy([*flags, "-x", *convert, "-o", str(output), url], proxy)]


def beet_import_new_args(folder: Path) -> list[str]:
    return ["beet", "import", "-A", "-q", "-m", str(folder)]


def beet_catalog_args(music: Path) -> list[str]:
    return ["beet", "import", "-A", "-C", "-M", "-W", "-q", str(music)]


def config_with_duplicate_action(text: str, action: str) -> str:
    data = yaml.safe_load(text) or {}
    data.setdefault("import", {})
    data["import"]["duplicate_action"] = action
    return yaml.safe_dump(data, sort_keys=False)


def _album_duplicate_keys(value) -> str:
    if isinstance(value, str):
        parts = value.split()
    elif isinstance(value, list):
        parts = [str(part) for part in value]
    else:
        parts = ["albumartist", "album"]
    if "mb_albumid" not in parts:
        parts.append("mb_albumid")
    return " ".join(parts)


def config_for_new_import(text: str, action: str) -> str:
    # albumartist+album matches another edition and skip drops the whole release; that skip is still logged, so a retry never runs.
    data = yaml.safe_load(config_with_duplicate_action(text, action)) or {}
    imported = data.setdefault("import", {})
    keys = imported.get("duplicate_keys")
    if not isinstance(keys, dict):
        keys = {}
    keys["album"] = _album_duplicate_keys(keys.get("album"))
    imported["duplicate_keys"] = keys
    imported["incremental"] = False
    return yaml.safe_dump(data, sort_keys=False)


def config_for_catalog(text: str) -> str:
    # An existing library is only indexed. move/copy/write would relocate or rewrite those files.
    data = yaml.safe_load(config_with_duplicate_action(text, "skip")) or {}
    imported = data.setdefault("import", {})
    imported["move"] = False
    imported["copy"] = False
    imported["write"] = False
    return yaml.safe_dump(data, sort_keys=False)
