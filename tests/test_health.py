from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_health_ok(monkeypatch, tmp_path):
    monkeypatch.setenv("MUSIC_DIR", str(tmp_path / "music"))
    monkeypatch.setenv("BEETSDIR", str(tmp_path / "beets"))
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))
    monkeypatch.setattr("server.app.shutil.which", lambda name: f"/usr/bin/{name}")
    from server.app import create_app

    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert Path(tmp_path / "music").is_dir()
    assert Path(tmp_path / "beets").is_dir()
    assert Path(tmp_path / "inbox").is_dir()


def test_health_refuses_without_tools(monkeypatch, tmp_path):
    monkeypatch.setenv("MUSIC_DIR", str(tmp_path / "music"))
    monkeypatch.setenv("BEETSDIR", str(tmp_path / "beets"))
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))
    monkeypatch.setattr("server.app.shutil.which", lambda name: None)
    from server.app import create_app

    with pytest.raises(RuntimeError, match="yt-dlp"):
        create_app()
