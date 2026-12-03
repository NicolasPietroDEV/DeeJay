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
    assert "search_concurrency: 1" in deejay
    (beets / "config.yaml").write_text("directory: keep-me\n")
    (beets / "deejay.yaml").write_text("sentinel: keep-deejay\n")
    ensure_config_files(music, beets)
    assert (beets / "config.yaml").read_text() == "directory: keep-me\n"
    assert (beets / "deejay.yaml").read_text() == "sentinel: keep-deejay\n"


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

    original_text = load_beets_text(beets)
    original = __import__("yaml").safe_load(original_text)
    updated = apply_form(original_text, {
        "paths": {"default": "A/$album/$title", "singleton": "S/$title", "comp": "A/$album/$title"},
        "duplicate_action": "keep",
        "write": False,
        "strong_rec_thresh": 0.1,
        "medium_rec_thresh": 0.3,
        "plugins": ["lyrics"],
    })
    parsed = __import__("yaml").safe_load(updated)
    assert parsed["paths"]["default"] == "A/$album/$title"
    assert parsed["paths"]["singleton"] == "S/$title"
    assert parsed["paths"]["comp"] == "A/$album/$title"
    assert parsed["import"]["duplicate_action"] == "keep"
    assert parsed["import"]["write"] is False
    assert parsed["import"]["copy"] is False
    assert parsed["match"]["strong_rec_thresh"] == 0.1
    assert parsed["match"]["medium_rec_thresh"] == 0.3
    assert parsed["plugins"] == ["lyrics"]
    assert "preferred" in parsed["match"]

    omitted = apply_form(original_text, {
        "paths": {"default": "A/$album/$title"},
        "duplicate_action": "keep",
    })
    kept = __import__("yaml").safe_load(omitted)
    assert kept["paths"]["default"] == "A/$album/$title"
    assert kept["paths"]["singleton"] == original["paths"]["singleton"]
    assert kept["paths"]["comp"] == original["paths"]["comp"]
    assert kept["import"]["duplicate_action"] == "keep"
    assert kept["import"]["write"] == original["import"]["write"]
    assert kept["match"]["strong_rec_thresh"] == original["match"]["strong_rec_thresh"]
    assert kept["match"]["medium_rec_thresh"] == original["match"]["medium_rec_thresh"]
    assert "preferred" in kept["match"]


def test_audio_format_defaults_validates_and_round_trips(tmp_path: Path):
    beets = tmp_path / "beets"
    beets.mkdir()
    (beets / "deejay.yaml").write_text("audio_format: mp3\n")
    assert load_deejay(beets).audio_format == "mp3"
    (beets / "deejay.yaml").write_text("audio_format: m4a\n")
    assert load_deejay(beets).audio_format == "m4a"
    (beets / "deejay.yaml").write_text("audio_format: ogg\n")
    assert load_deejay(beets).audio_format == "original"
    save_deejay(beets, DeejaySettings("", True, False, 1, "flac"))
    assert load_deejay(beets).audio_format == "flac"
    assert "audio_format: flac" in (beets / "deejay.yaml").read_text()


def test_search_concurrency_defaults_clamps_and_round_trips(tmp_path: Path):
    beets = tmp_path / "beets"
    beets.mkdir()
    original = 'ytdlp_proxy: "keep"\nprefer_albums: false\nban_compilations: true\n'
    (beets / "deejay.yaml").write_text(original)
    loaded = load_deejay(beets)
    assert loaded.search_concurrency == 1
    assert loaded.ytdlp_proxy == "keep"
    assert loaded.prefer_albums is False
    assert loaded.ban_compilations is True
    assert (beets / "deejay.yaml").read_text() == original

    (beets / "deejay.yaml").write_text("search_concurrency: 0\n")
    assert load_deejay(beets).search_concurrency == 1
    (beets / "deejay.yaml").write_text("search_concurrency: 9\n")
    assert load_deejay(beets).search_concurrency == 2
    (beets / "deejay.yaml").write_text("search_concurrency: nope\n")
    assert load_deejay(beets).search_concurrency == 1

    save_deejay(beets, DeejaySettings("http://proxy:1", False, True, 9))
    saved = load_deejay(beets)
    assert saved == DeejaySettings("http://proxy:1", False, True, 2)
    assert "search_concurrency: 2" in (beets / "deejay.yaml").read_text()
    save_deejay(beets, DeejaySettings("http://proxy:1", False, True, 0))
    assert load_deejay(beets).search_concurrency == 1
    assert "search_concurrency: 1" in (beets / "deejay.yaml").read_text()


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


def test_non_mapping_beets_yaml_keeps_previous(tmp_path: Path):
    music = tmp_path / "music"
    beets = tmp_path / "beets"
    music.mkdir()
    ensure_config_files(music, beets)
    previous = load_beets_text(beets)
    try:
        save_beets_text(beets, "[]\n")
        raised = False
    except ValueError:
        raised = True
    assert raised
    assert load_beets_text(beets) == previous
