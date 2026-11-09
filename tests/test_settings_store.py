from pathlib import Path

from server.settings_store import (
    ensure_config_files,
    load_beets_text,
    load_deejay,
    save_beets_text,
    save_deejay,
)
from server.domain import DeejaySettings


def test_creates_defaults_once(tmp_path: Path):
    music = tmp_path / "music"
    beets = tmp_path / "beets"
    music.mkdir()
    ensure_config_files(music, beets)
    config = (beets / "config.yaml").read_text()
    deejay = (beets / "deejay.yaml").read_text()
    assert f"directory: {music}" in config
    assert "duplicate_action: skip" in config
    assert "incremental: yes" in config
    assert "$albumartist/$album%aunique{}/$track $title" in config
    assert "ytdlp_proxy:" in deejay
    assert "prefer_albums: true" in deejay
    assert "ban_compilations: false" in deejay
    (beets / "config.yaml").write_text("directory: keep-me\n")
    ensure_config_files(music, beets)
    assert (beets / "config.yaml").read_text() == "directory: keep-me\n"


def test_form_save_merges_proxy_without_touching_beets_yaml(tmp_path: Path):
    music = tmp_path / "music"
    beets = tmp_path / "beets"
    music.mkdir()
    ensure_config_files(music, beets)
    original = load_beets_text(beets)
    save_deejay(beets, DeejaySettings(ytdlp_proxy="http://proxy:1", prefer_albums=False, ban_compilations=True))
    loaded = load_deejay(beets)
    assert loaded.ytdlp_proxy == "http://proxy:1"
    assert loaded.prefer_albums is False
    assert loaded.ban_compilations is True
    assert load_beets_text(beets) == original


def test_form_changes_only_its_keys(tmp_path: Path):
    music = tmp_path / "music"
    beets = tmp_path / "beets"
    music.mkdir()
    ensure_config_files(music, beets)
    from server.settings_store import apply_form

    updated = apply_form(load_beets_text(beets), {
        "paths": {"default": "A/$album/$title", "singleton": "S/$title", "comp": "A/$album/$title"},
        "duplicate_action": "keep",
        "write": False,
        "strong_rec_thresh": 0.1,
        "medium_rec_thresh": 0.3,
        "plugins": ["lyrics"],
    })
    parsed = __import__("yaml").safe_load(updated)
    assert parsed["paths"]["default"] == "A/$album/$title"
    assert parsed["import"]["duplicate_action"] == "keep"
    assert parsed["import"]["copy"] is False
    assert parsed["plugins"] == ["lyrics"]
    assert "preferred" in parsed["match"]


def test_invalid_beets_yaml_keeps_previous(tmp_path: Path):
    music = tmp_path / "music"
    beets = tmp_path / "beets"
    music.mkdir()
    ensure_config_files(music, beets)
    previous = load_beets_text(beets)
    try:
        save_beets_text(beets, "paths: [\n")
        raised = False
    except ValueError:
        raised = True
    assert raised
    assert load_beets_text(beets) == previous
