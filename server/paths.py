import os
from pathlib import Path


def music_dir() -> Path:
    return Path(os.environ.get("MUSIC_DIR", "/music"))


def beets_dir() -> Path:
    return Path(os.environ.get("BEETSDIR", "/data/beets"))


def inbox_dir() -> Path:
    return Path(os.environ.get("INBOX_DIR", "/data/inbox"))


def ensure_directories() -> None:
    for path in (music_dir(), beets_dir(), inbox_dir()):
        path.mkdir(parents=True, exist_ok=True)
