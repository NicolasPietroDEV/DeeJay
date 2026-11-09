import threading

from fastapi.testclient import TestClient

from server.app import create_app
from server.domain import DeejaySettings, Release, Track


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
