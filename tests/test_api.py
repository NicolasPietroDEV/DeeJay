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
        def search(self, query, artist="", track="", album=""):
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


def _completed(code, out="", err=""):
    class Result:
        pass
    result = Result()
    result.returncode = code
    result.stdout = out
    result.stderr = err
    return result


def test_invalid_config_leaves_both_settings_files(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    beets = tmp_path / "beets"
    beets.mkdir()
    deejay = 'ytdlp_proxy: "old"\nprefer_albums: true\nban_compilations: false\n'
    (beets / "deejay.yaml").write_text(deejay)
    (beets / "config.yaml").write_text("a: [\n")
    from server.settings_store import load_beets_text, load_deejay, save_beets_text, save_deejay

    class Deps:
        def settings(self):
            return load_deejay(beets)

        def save_settings(self, settings):
            save_deejay(beets, settings)

        def beets_text(self):
            return load_beets_text(beets)

        def save_beets_text(self, text):
            save_beets_text(beets, text)

    client = TestClient(create_app(Deps()))
    body = {"ytdlp_proxy": "http://proxy:9", "prefer_albums": False, "duplicate_action": "skip"}
    for broken in ("a: [\n", "- just\n"):
        (beets / "config.yaml").write_text(broken)
        response = client.put("/api/settings", json=body)
        assert response.status_code == 400
        assert "editor" in response.json()["detail"]
        assert (beets / "deejay.yaml").read_text() == deejay
        assert (beets / "config.yaml").read_text() == broken


def test_library_command_lists_items(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    seen = []

    def fake_run(args, **kwargs):
        seen.append(list(args))
        return _completed(0, out="Radiohead\tOK Computer\tAirbag\t/music/airbag.flac\n")

    monkeypatch.setattr("server.app.subprocess.run", fake_run)
    from server.app import Deps

    lines = Deps().library_lines()
    assert seen[0][:3] == ["beet", "ls", "-f"]
    assert "-a" not in seen[0]
    assert seen[0][3] == "$artist\t$album\t$title\t$path"
    assert lines == ["Radiohead\tOK Computer\tAirbag\t/music/airbag.flac"]

    class Api:
        def library_lines(self):
            return lines

    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    client = TestClient(create_app(Api()))
    assert client.get("/api/library").json() == {"items": [{
        "artist": "Radiohead",
        "album": "OK Computer",
        "title": "Airbag",
        "path": "/music/airbag.flac",
    }]}


def test_default_job_passes_download_tags(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    monkeypatch.setattr("server.app.subprocess.run", lambda *args, **kwargs: _completed(1, err="no beet"))
    recorded = {}
    started = threading.Event()

    def fake_run_job(self, job_id, run_command, existing_paths, duplicate_action, beets_text, write_tags=None, proxy=""):
        recorded["write_tags"] = write_tags
        started.set()

    monkeypatch.setattr("server.jobs.JobStore.run_job", fake_run_job)
    monkeypatch.setattr(
        "server.app.Deps.release",
        lambda self, mbid: ({"title": "Album", "artist": "Artist", "date": "1999"}, []),
    )
    from server.app import write_download_tags

    client = TestClient(create_app())
    response = client.post("/api/jobs", json={"release_mbid": "rel", "tracks": [
        {"recording_id": "rec", "title": "A", "url": "https://music.youtube.com/watch?v=a", "selected": True}
    ]})
    assert response.status_code == 200
    assert started.wait(2)
    assert recorded["write_tags"] is write_download_tags


def test_catalog_forces_skip_and_keeps_user_config(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    beets = tmp_path / "beets"
    beets.mkdir()
    user = "directory: /music\nimport:\n  duplicate_action: remove\n"
    (beets / "config.yaml").write_text(user)
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = list(args)
        config = Path(args[args.index("--config") + 1])
        captured["temp"] = config.read_text()
        return _completed(0)

    monkeypatch.setattr("server.app.subprocess.run", fake_run)
    create_app()
    _wait_catalog(beets)
    args = captured["args"]
    assert args[0] == "beet" and "--config" in args
    assert "-A" in args and "-C" in args and "-M" in args and "-W" in args and "-q" in args
    assert "-m" not in args
    assert "duplicate_action: skip" in captured["temp"]
    assert "move: false" in captured["temp"]
    assert "copy: false" in captured["temp"]
    assert "write: false" in captured["temp"]
    assert (beets / "config.yaml").read_text() == user


def test_beets_editor_rejects_without_replacing_file(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    beets = tmp_path / "beets"
    beets.mkdir()
    original = "import:\n  duplicate_action: skip\n"
    (beets / "config.yaml").write_text(original)
    (beets / "deejay.yaml").write_text('ytdlp_proxy: ""\nprefer_albums: true\nban_compilations: false\n')
    from server.settings_store import load_beets_text, save_beets_text

    class Deps:
        def __init__(self):
            self.calls = []
            self.code = 1

        def beets_text(self):
            return load_beets_text(beets)

        def save_beets_text(self, text):
            save_beets_text(beets, text)

        def run_command(self, args):
            self.calls.append(list(args))
            self.temp = Path(args[args.index("--config") + 1]).read_text()
            return self.code

    deps = Deps()
    client = TestClient(create_app(deps))
    offered = "import:\n  duplicate_action: remove\n"
    rejected = client.put("/api/settings/beets", json={"text": offered})
    assert rejected.status_code == 400
    assert (beets / "config.yaml").read_text() == original
    assert deps.calls[0][0] == "beet" and deps.calls[0][-1] == "config" and "--config" in deps.calls[0]
    assert deps.temp == offered
    deps.code = 0
    saved = client.put("/api/settings/beets", json={"text": offered})
    assert saved.status_code == 200
    assert (beets / "config.yaml").read_text() == offered


def test_get_settings_rejects_unreadable_config(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    beets = tmp_path / "beets"
    beets.mkdir()
    deejay = 'ytdlp_proxy: "old"\nprefer_albums: true\nban_compilations: false\n'
    broken = "paths: [\n"
    (beets / "deejay.yaml").write_text(deejay)
    (beets / "config.yaml").write_text(broken)
    from server.settings_store import load_beets_text, load_deejay, save_beets_text, save_deejay

    class Deps:
        def settings(self):
            return load_deejay(beets)

        def save_settings(self, settings):
            save_deejay(beets, settings)

        def beets_text(self):
            return load_beets_text(beets)

        def save_beets_text(self, text):
            save_beets_text(beets, text)

    client = TestClient(create_app(Deps()))
    response = client.get("/api/settings")
    assert response.status_code == 400
    assert "editor" in response.json()["detail"]
    assert (beets / "deejay.yaml").read_text() == deejay
    assert (beets / "config.yaml").read_text() == broken


def test_settings_search_concurrency_get_put_and_reject_string(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    beets = tmp_path / "beets"
    beets.mkdir()
    deejay = 'ytdlp_proxy: ""\nprefer_albums: true\nban_compilations: false\n'
    (beets / "deejay.yaml").write_text(deejay)
    (beets / "config.yaml").write_text("import:\n  duplicate_action: skip\n")
    from server.settings_store import load_beets_text, load_deejay, save_beets_text, save_deejay

    class Deps:
        def settings(self):
            return load_deejay(beets)

        def save_settings(self, settings):
            save_deejay(beets, settings)

        def beets_text(self):
            return load_beets_text(beets)

        def save_beets_text(self, text):
            save_beets_text(beets, text)

    client = TestClient(create_app(Deps()))
    got = client.get("/api/settings")
    assert got.status_code == 200
    assert got.json()["search_concurrency"] == 1
    assert got.json()["ytdlp_proxy"] == ""
    assert got.json()["prefer_albums"] is True
    assert got.json()["ban_compilations"] is False
    assert (beets / "deejay.yaml").read_text() == deejay

    updated = client.put("/api/settings", json={"search_concurrency": 2, "ytdlp_proxy": "http://proxy:1"})
    assert updated.status_code == 200
    assert updated.json()["search_concurrency"] == 2
    assert updated.json()["ytdlp_proxy"] == "http://proxy:1"
    kept = client.put("/api/settings", json={"prefer_albums": False})
    assert kept.status_code == 200
    assert kept.json()["search_concurrency"] == 2
    assert kept.json()["prefer_albums"] is False
    low = client.put("/api/settings", json={"search_concurrency": 0})
    assert low.status_code == 200
    assert low.json()["search_concurrency"] == 1
    high = client.put("/api/settings", json={"search_concurrency": 9})
    assert high.status_code == 200
    assert high.json()["search_concurrency"] == 2
    before_reject = (beets / "deejay.yaml").read_text()
    rejected = client.put("/api/settings", json={"search_concurrency": "dois"})
    assert rejected.status_code == 400
    assert rejected.json()["detail"] == "Buscas simultâneas deve ser 1 ou 2."
    assert (beets / "deejay.yaml").read_text() == before_reject
    assert load_deejay(beets).search_concurrency == 2


def test_unreadable_config_fails_job_without_commands(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    calls = []

    class Deps:
        def beets_text(self):
            return "paths: [\n"

        def run_command(self, args):
            calls.append(list(args))
            return 0

        def settings(self):
            return DeejaySettings("", True, True)

        def library_lines(self):
            return []

        def catalog_done(self):
            return True

    client = TestClient(create_app(Deps()))
    created = client.post("/api/jobs", json={"release_mbid": "rel", "tracks": [
        {"recording_id": "rec", "title": "A", "url": "https://music.youtube.com/watch?v=a", "selected": True}
    ]})
    assert created.status_code == 200
    job_id = created.json()["id"]
    deadline = time.time() + 2
    job = {}
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job.get("status") == "failed":
            break
        time.sleep(0.02)
    assert job.get("status") == "failed"
    assert "config" in job.get("log", "").lower()
    assert calls == []


def test_review_post_fills_release_tags(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    monkeypatch.setattr("server.app.subprocess.run", lambda *args, **kwargs: _completed(0))
    monkeypatch.setattr("server.musicbrainz._LAST", 0.0)
    payload = {
        "title": "OK Computer",
        "date": "1997-05-21",
        "artist-credit": [{"name": "Radiohead"}],
        "media": [{"tracks": [{
            "position": 2,
            "title": "Paranoid Android",
            "recording": {"id": "rec-1", "length": 383000},
            "artist-credit": [{"name": "Radiohead"}],
        }]}],
    }
    calls = []

    def fake_get(url, params):
        calls.append((url, params))
        return payload

    monkeypatch.setattr("server.app._mb_get", fake_get)
    seen = []
    monkeypatch.setattr("server.app.write_download_tags", lambda path, tags: seen.append(dict(tags)))
    client = TestClient(create_app())
    response = client.post("/api/jobs", json={
        "release_mbid": "rel-1",
        "tracks": [{
            "recording_id": "rec-1",
            "title": "Paranoid Android",
            "artist": "Radiohead",
            "url": "https://music.youtube.com/watch?v=a",
            "selected": True,
        }],
    })
    assert response.status_code == 200
    deadline = time.time() + 2
    while time.time() < deadline and not seen:
        time.sleep(0.02)
    assert calls == [(
        "https://musicbrainz.org/ws/2/release/rel-1",
        {"inc": "recordings+artist-credits", "fmt": "json"},
    )]
    assert seen == [{
        "artist": "Radiohead",
        "album": "OK Computer",
        "albumartist": "Radiohead",
        "title": "Paranoid Android",
        "tracknumber": "2",
        "date": "1997-05-21",
        "musicbrainz_albumid": "rel-1",
        "musicbrainz_trackid": "rec-1",
    }]


def test_ytdlp_permits_stop_at_two(monkeypatch):
    from server.app import _YTDLP_SLOTS, _run

    monkeypatch.setattr("server.app.subprocess.run", lambda *args, **kwargs: _completed(0))
    first = _YTDLP_SLOTS.acquire(blocking=False)
    second = _YTDLP_SLOTS.acquire(blocking=False)
    try:
        assert first and second
        assert _YTDLP_SLOTS.acquire(blocking=False) is False
        assert _run(["beet", "ls"]).returncode == 0
    finally:
        if second:
            _YTDLP_SLOTS.release()
        if first:
            _YTDLP_SLOTS.release()


def test_client_routes_reload_index(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    root = tmp_path / "root"
    dist = root / "web" / "dist"
    dist.mkdir(parents=True)
    index = "<!doctype html><title>DeeJay</title>"
    png = b"\x89PNG\r\n\x1a\n"
    (dist / "index.html").write_text(index)
    (dist / "Deejay.png").write_bytes(png)
    monkeypatch.setattr("server.app._ROOT", root)

    class Deps:
        def settings(self):
            return DeejaySettings("", True, False)

    client = TestClient(create_app(Deps()))
    for path in ("/library", "/jobs", "/settings", "/review/rel-1"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.text == index
    missing = client.get("/api/missing")
    assert missing.status_code == 404
    assert missing.text != index
    assert client.get("/Deejay.png").content == png


def test_candidates_use_artists_and_duration_and_drop_repeat_ids(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    payload = {"entries": [
        {
            "id": "good", "title": "Paranoid Android", "channel": "Topic", "duration": 383,
            "artists": [{"name": "Radiohead"}], "artist": "Radiohead",
        },
        {"id": "good", "title": "Paranoid Android duplicate", "duration": 383, "artists": ["Radiohead"]},
        {
            "id": "wrong-artist", "title": "Paranoid Android", "channel": "Someone", "duration": 383,
            "artists": ["Not Them"], "artist": "Not Them",
        },
        {
            "id": "wrong-length", "title": "Paranoid Android", "channel": "Radiohead", "duration": 20,
            "artists": ["Radiohead"],
        },
    ]}

    def fake_run(args, env=None):
        assert args[0] == "yt-dlp"
        assert "--flat-playlist" not in args
        assert "--js-runtimes" not in args
        return _completed(0, json.dumps(payload))

    monkeypatch.setattr("server.app._run", fake_run)
    from server.app import Deps

    found = Deps().candidates(Track("rec", 1, "Paranoid Android", "Radiohead", 383), "Radiohead Paranoid Android", "")
    by_id = {item.video_id: item for item in found}
    assert [item.video_id for item in found] == ["good", "wrong-artist", "wrong-length"]
    assert by_id["good"].channel == "Topic"
    assert by_id["good"].duration == 383
    assert by_id["good"].confidence != 71
    assert by_id["good"].confidence > by_id["wrong-artist"].confidence
    assert by_id["good"].confidence > by_id["wrong-length"].confidence


def test_release_header_comes_from_one_lookup(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    calls = []

    class Deps:
        def release(self, mbid):
            calls.append(mbid)
            return {"title": "OK Computer", "artist": "Radiohead", "date": "1997-05-21"}, [
                Track("rec-1", 2, "Paranoid Android", "Radiohead", 383),
            ]

        def tracks(self, mbid):
            calls.append("tracks")
            return [Track("other", 1, "Nope", "Nope", 1)]

        def library_lines(self):
            return []

    client = TestClient(create_app(Deps()))
    response = client.get("/api/releases/rel-1")
    body = response.json()
    assert body["release"] == {"title": "OK Computer", "artist": "Radiohead", "date": "1997-05-21"}
    assert [track["recording_id"] for track in body["tracks"]] == ["rec-1"]
    assert calls == ["rel-1"]


def test_release_without_lookup_returns_an_empty_header(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")

    class Deps:
        def tracks(self, mbid):
            return [Track("rec", 1, "A", "Artist", 1)]

        def library_lines(self):
            return []

    client = TestClient(create_app(Deps()))
    body = client.get("/api/releases/rel").json()
    assert body["release"] == {"title": "", "artist": "", "date": ""}
    assert body["tracks"][0]["title"] == "A"


def test_get_release_fetches_musicbrainz_once(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    monkeypatch.setattr("server.app.subprocess.run", lambda *args, **kwargs: _completed(0))
    monkeypatch.setattr("server.musicbrainz._LAST", 0.0)
    calls = []

    def fake_get(url, params):
        calls.append(url)
        return {
            "title": "OK Computer",
            "date": "1997-05-21",
            "artist-credit": [{"name": "Radiohead"}],
            "media": [{"tracks": [{
                "position": 1,
                "title": "Airbag",
                "recording": {"id": "rec-1", "length": 1000},
                "artist-credit": [{"name": "Radiohead"}],
            }]}],
        }

    monkeypatch.setattr("server.app._mb_get", fake_get)
    client = TestClient(create_app())
    body = client.get("/api/releases/rel-1").json()
    assert calls == ["https://musicbrainz.org/ws/2/release/rel-1"]
    assert body["release"] == {"title": "OK Computer", "artist": "Radiohead", "date": "1997-05-21"}
    assert body["tracks"][0]["recording_id"] == "rec-1"
    assert body["tracks"][0]["length_seconds"] == 1


def test_candidates_can_limit_to_recording_ids(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")
    searched = []

    class Deps:
        def tracks(self, mbid):
            return [
                Track("a", 1, "Airbag", "Radiohead", 1),
                Track("b", 2, "Paranoid Android", "Radiohead", 2),
            ]

        def candidates(self, track, query, proxy):
            searched.append(track.recording_id)
            return []

        def settings(self):
            return DeejaySettings("", True, False)

    client = TestClient(create_app(Deps()))
    everything = client.post("/api/releases/rel/candidates")
    assert [item["recording_id"] for item in everything.json()["tracks"]] == ["a", "b"]
    assert searched == ["a", "b"]
    searched.clear()
    filtered = client.post("/api/releases/rel/candidates", params=[("recording_id", "b")])
    assert [item["recording_id"] for item in filtered.json()["tracks"]] == ["b"]
    assert searched == ["b"]


def test_job_api_stores_release_names_and_download_error(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr("server.app.shutil.which", lambda name: "/usr/bin/tool")

    class Deps:
        def run_command(self, args):
            if args and args[0] == "yt-dlp":
                self.last_stderr = "WARNING: retrying\nERROR: HTTP Error 403: Forbidden\n"
                return 1
            return 0

        def settings(self):
            return DeejaySettings("", True, False)

        def beets_text(self):
            return "import:\n  duplicate_action: skip\n"

        def library_lines(self):
            return []

        def catalog_done(self):
            return True

    client = TestClient(create_app(Deps()))
    created = client.post("/api/jobs", json={
        "release_mbid": "rel",
        "release_title": "OK Computer",
        "release_artist": "Radiohead",
        "tracks": [{
            "recording_id": "a",
            "title": "A",
            "url": "https://music.youtube.com/watch?v=a",
            "selected": True,
        }],
    })
    assert created.status_code == 200
    job_id = created.json()["id"]
    deadline = time.time() + 2
    job = {}
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job.get("status") == "failed":
            break
        time.sleep(0.02)
    listed = client.get("/api/jobs").json()
    assert job["status"] == "failed"
    assert job["title"] == "OK Computer"
    assert job["artist"] == "Radiohead"
    assert job["tracks"][0]["error"] == "ERROR: HTTP Error 403: Forbidden"
    assert "ERROR: HTTP Error 403: Forbidden" in job["log"]
    assert listed[0]["title"] == "OK Computer"
    assert listed[0]["artist"] == "Radiohead"


def test_release_json_hides_status_and_date():
    from server.app import _release_json

    item = Release(
        "rel", "Radiohead", "OK Computer", "1997", "album", (), 12,
        status="Official", date="1997-05-21",
    )
    payload = _release_json(item)
    assert payload["year"] == "1997"
    assert "status" not in payload
    assert "date" not in payload


def test_deps_stderr_reaches_a_failed_track(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)

    def fake_run(args, env=None):
        return _completed(1, err="WARNING: ignore\nERROR: HTTP Error 403: Forbidden\n")

    monkeypatch.setattr("server.app._run", fake_run)
    from server.app import Deps
    from server.jobs import JobStore

    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [{
        "recording_id": "a",
        "title": "A",
        "url": "https://music.youtube.com/watch?v=a",
        "selected": True,
    }])
    store.run_job(job["id"], Deps().run_command, [], "skip", "import:\n  duplicate_action: skip\n")
    saved = store.get(job["id"])
    assert saved["status"] == "failed"
    assert saved["tracks"][0]["error"] == "ERROR: HTTP Error 403: Forbidden"
    assert saved["log"] == "ERROR: HTTP Error 403: Forbidden"
