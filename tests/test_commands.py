from pathlib import Path

from server.commands import (
    beet_catalog_args,
    beet_import_new_args,
    config_with_duplicate_action,
    yt_download_args,
    yt_search_args,
    yt_search_url,
)


def test_search_uses_youtube_music_songs_and_optional_proxy():
    url = yt_search_url("Radiohead Paranoid Android")
    assert url.startswith("https://music.youtube.com/search?q=")
    assert url.endswith("#songs")
    assert "youtube.com/results" not in url
    plain = yt_search_args("Radiohead Paranoid Android", "")
    proxied = yt_search_args("Radiohead Paranoid Android", "http://proxy:1")
    assert "--proxy" not in plain
    assert "--flat-playlist" not in plain
    assert "--js-runtimes" not in plain
    assert "--js-runtimes" not in proxied
    assert plain[plain.index("-J") + 1 : plain.index("-J") + 3] != ["--audio-format"]
    assert "--proxy" in proxied
    assert proxied[proxied.index("--proxy") + 1] == "http://proxy:1"
    assert "--playlist-end" in plain and plain[plain.index("--playlist-end") + 1] == "5"


def test_download_extracts_audio_without_transcoding():
    args = yt_download_args("https://music.youtube.com/watch?v=abc", Path("/data/inbox/job/track.%(ext)s"), "", [])
    assert args[0] == "yt-dlp"
    assert "-x" in args
    assert "--audio-format" not in args
    assert "--proxy" not in args
    assert "--js-runtimes" not in args


def test_js_runtime_is_download_only(monkeypatch):
    from server.commands import js_runtime_args

    assert js_runtime_args(lambda name: "/usr/bin/node") == ["--js-runtimes", "node"]
    assert js_runtime_args(lambda name: None) == []
    monkeypatch.setattr("server.commands.js_runtime_args", lambda: ["--js-runtimes", "node"])
    search = yt_search_args("Radiohead", "http://proxy:1")
    assert search[:3] == ["yt-dlp", "--proxy", "http://proxy:1"]
    assert "--js-runtimes" not in search
    assert "--flat-playlist" not in search
    assert "-J" in search and search[search.index("--playlist-end") + 1] == "5"
    assert search[-1] == yt_search_url("Radiohead")
    download = yt_download_args("https://music.youtube.com/watch?v=abc", Path("/out.%(ext)s"), "http://proxy:1")
    assert download[:5] == ["yt-dlp", "--proxy", "http://proxy:1", "--js-runtimes", "node"]
    assert "-x" in download and "--audio-format" not in download
    explicit = yt_download_args(
        "https://music.youtube.com/watch?v=abc", Path("/out.%(ext)s"), "", ["--js-runtimes", "node"],
    )
    assert explicit[:3] == ["yt-dlp", "--js-runtimes", "node"]
    omitted = yt_download_args(
        "https://music.youtube.com/watch?v=abc", Path("/out.%(ext)s"), "", js_runtime_args(lambda name: None),
    )
    assert "--js-runtimes" not in omitted


def test_beet_commands_never_remove():
    new = beet_import_new_args(Path("/data/inbox/job"))
    catalog = beet_catalog_args(Path("/music"))
    assert new[:4] == ["beet", "import", "-A", "-q"]
    assert "-m" in new
    assert "-C" not in new
    assert catalog[:6] == ["beet", "import", "-A", "-C", "-W", "-q"]
    assert "/music" == catalog[-1]
    assert "remove" not in new
    assert "remove" not in catalog


def test_refusal_forces_skip_in_a_copy():
    original = "import:\n  duplicate_action: remove\n"
    copied = config_with_duplicate_action(original, "skip")
    assert "duplicate_action: skip" in copied
    assert original == "import:\n  duplicate_action: remove\n"
