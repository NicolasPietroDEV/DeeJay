from pathlib import Path
from urllib.parse import quote_plus

import yaml


def yt_search_url(query: str) -> str:
    return f"https://music.youtube.com/search?q={quote_plus(query)}#songs"


def _proxy(args: list[str], proxy: str) -> list[str]:
    if proxy.strip():
        return ["--proxy", proxy.strip(), *args]
    return args


def yt_search_args(query: str, proxy: str) -> list[str]:
    return ["yt-dlp", *_proxy(["-J", "--flat-playlist", "--playlist-end", "5", yt_search_url(query)], proxy)]


def yt_download_args(url: str, output: Path, proxy: str) -> list[str]:
    return ["yt-dlp", *_proxy(["-x", "-o", str(output), url], proxy)]


def beet_import_new_args(folder: Path) -> list[str]:
    return ["beet", "import", "-A", "-q", "-m", str(folder)]


def beet_catalog_args(music: Path) -> list[str]:
    return ["beet", "import", "-A", "-C", "-W", "-q", str(music)]


def config_with_duplicate_action(text: str, action: str) -> str:
    data = yaml.safe_load(text) or {}
    data.setdefault("import", {})
    data["import"]["duplicate_action"] = action
    return yaml.safe_dump(data, sort_keys=False)
