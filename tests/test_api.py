import base64
import json
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.domain import DeejaySettings, Release, Track
from server.library_index import already_in_library

# One silent MP3 frame so mutagen can write tags without a download.
_TINY_MP3 = base64.b64decode(
    "SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU5LjI3LjEwMAAAAAAAAAAAAAAA/+M4wAAAAAAAAAAAAEluZm8AAAAPAAAAAwAAAbAAqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq1dXV1dXV1dXV1dXV1dXV1dXV1dXV1dXV1dXV1dXV1dXV////////////////////////////////////////////AAAAAExhdmM1OS4zNwAAAAAAAAAAAAAAACQC8AAAAAAAAAGw9wq7sAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/+MYxAAAAANIAAAAAExBTUUzLjEwMFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV/+MYxDsAAANIAAAAAFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV/+MYxHYAAANIAAAAAFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV"
)


def test_search_reports_ban_and_second_job_warns(monkeypatch, tmp_path):
    monkeypatch.setenv("MUSIC_DIR", str(tmp_path / "music"))
    monkeypatch.setenv("BEETSDIR", str(tmp_path / "beets"))
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    hold = threading.Event()  # stays unset so the first job remains active

    class Deps:
        def search(self, query):
            return [], True

        def tracks(self, mbid):
            return [Track("rec", 1, "A", "Artist", 180)]

        def candidates(self, track, query, proxy):
            if query == "manual":
                return []
            return []

        def library_lines(self):
            return []

        def album_ids(self):
            return set()

        def settings(self):
            return DeejaySettings("", True, True)

        def save_settings(self, settings):
            return None

        def beets_text(self):
            return "import:\n  duplicate_action: skip\n"

        def save_beets_text(self, text):
            if "[" in text:
                raise ValueError("invalid yaml")

        def run_command(self, args):
            hold.wait()
            return 0

        def catalog_done(self):
            return False

    client = TestClient(create_app(Deps()))
    search = client.get("/api/search", params={"q": "hits"})
    assert search.status_code == 200
    assert search.json()["hidden_by_ban"] is True
    first = client.post("/api/jobs", json={"release_mbid": "rel", "tracks": [
        {"recording_id": "rec", "title": "A", "url": "https://music.youtube.com/watch?v=a", "selected": True}
    ]})
    assert first.status_code == 200
    assert any("incompleta" in note for note in first.json()["warnings"])
    second = client.post("/api/jobs", json={"release_mbid": "rel", "tracks": [
        {"recording_id": "rec", "title": "A", "url": "https://music.youtube.com/watch?v=a", "selected": True}
    ]})
    assert any("andamento" in note for note in second.json()["warnings"])


def test_proxy_failure_is_not_a_missing_track(monkeypatch, tmp_path):
    monkeypatch.setenv("MUSIC_DIR", str(tmp_path / "music"))
    monkeypatch.setenv("BEETSDIR", str(tmp_path / "beets"))
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    from server.app import ProxyError, create_app

    class Deps:
        def candidates(self, track, query, proxy):
            raise ProxyError("connection refused")

        def settings(self):
            return DeejaySettings("http://proxy:1", True, False)

    client = TestClient(create_app(Deps()))
    response = client.post("/api/candidates/search", json={"query": "paranoid", "artist": "Radiohead", "title": "Paranoid Android", "duration": 383})
    assert response.status_code == 502
    assert response.json()["error"] == "proxy"


def _env(monkeypatch, root: Path) -> None:
    monkeypatch.setenv("MUSIC_DIR", str(root / "music"))
    monkeypatch.setenv("BEETSDIR", str(root / "beets"))
    monkeypatch.setenv("INBOX_DIR", str(root / "inbox"))


def test_track_lines_match_with_and_without_mbid(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    seen = []

    def fake_run(args, **kwargs):
        seen.append(list(args))
        class Result:
            returncode = 0
            stdout = (
                "mb_trackid:\tRadiohead\tParanoid Android\t/music/pa.flac\n"
                "mb_trackid:abc\tRadiohead\tCreep\t/music/creep.flac\n"
            )
            stderr = ""
        return Result()

    monkeypatch.setattr("server.app.subprocess.run", fake_run)
    from server.app import Deps

    lines = Deps().track_lines()
    assert seen and seen[0][:2] == ["beet", "ls"] and "-a" not in seen[0]
    assert any(line.startswith("Radiohead\tParanoid Android\t") for line in lines)
    assert already_in_library(lines, "", "Radiohead", "Paranoid Android") == "/music/pa.flac"
    assert already_in_library(lines, "abc", "Nope", "Nope") == "/music/creep.flac"


def test_candidate_stderr_proxy_is_not_a_miss(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    stderr = {"text": "ERROR: Unable to connect to proxy"}

    def fake_run(args, **kwargs):
        assert args[0] == "yt-dlp"
        class Result:
            pass
        result = Result()
        result.returncode = 1
        result.stdout = ""
        result.stderr = stderr["text"]
        return result

    monkeypatch.setattr("server.app.subprocess.run", fake_run)
    from server.app import Deps, ProxyError

    deps = Deps()
    track = Track("rec", 1, "Paranoid Android", "Radiohead", 383)
    with pytest.raises(ProxyError):
        deps.candidates(track, "paranoid", "http://proxy:1")
    stderr["text"] = "video unavailable"
    assert deps.candidates(track, "paranoid", "http://proxy:1") == []


def _wait_catalog(beets: Path) -> str:
    marker = beets / "catalog.done"
    jobs_path = beets / "jobs.json"
    deadline = time.time() + 2
    while time.time() < deadline:
        if marker.is_file():
            return "marker"
        if jobs_path.is_file():
            jobs = json.loads(jobs_path.read_text() or "[]")
            for job in jobs:
                if job.get("release_mbid") == "catalog" and job.get("status") in {"failed", "done"}:
                    return job["status"]
        time.sleep(0.02)
    raise AssertionError("catalog thread did not finish")


def test_catalog_marker_follows_exit_code(monkeypatch, tmp_path):
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    mode = {"value": "bad"}

    def fake_run(args, **kwargs):
        assert args[0] == "beet"
        if mode["value"] == "missing":
            raise FileNotFoundError("beet")
        class Result:
            returncode = 0 if mode["value"] == "ok" else 1
            stdout = ""
            stderr = "failed"
        return Result()

    monkeypatch.setattr("server.app.subprocess.run", fake_run)

    def run(name: str) -> Path:
        root = tmp_path / name
        _env(monkeypatch, root)
        mode["value"] = name
        create_app()
        beets = root / "beets"
        _wait_catalog(beets)
        return beets

    assert not (run("bad") / "catalog.done").exists()
    assert not (run("missing") / "catalog.done").exists()
    assert (run("ok") / "catalog.done").is_file()


def test_write_download_tags_roundtrip(tmp_path):
    from mutagen import File

    from server.app import write_download_tags

    folder = tmp_path / "inbox"
    folder.mkdir()
    (folder / "rec.mp3").write_bytes(_TINY_MP3)
    tags = {
        "artist": "Radiohead",
        "album": "OK Computer",
        "albumartist": "Radiohead",
        "title": "Paranoid Android",
        "tracknumber": "2",
        "date": "1997",
        "musicbrainz_albumid": "rel",
        "musicbrainz_trackid": "rec",
    }
    write_download_tags(folder / "rec.%(ext)s", tags)
    saved = File(folder / "rec.mp3", easy=True)
    for key, value in tags.items():
        assert saved[key] == [value]
    write_download_tags(folder / "missing.%(ext)s", tags)
