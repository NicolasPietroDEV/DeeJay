from pathlib import Path

from server.jobs import JobStore


def _beet_imports(calls):
    return [args for args in calls if args[:1] == ["beet"] and "import" in args]


def test_one_failed_track_still_imports_the_rest(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        {"recording_id": "a", "title": "A", "url": "https://music.youtube.com/watch?v=a", "selected": True},
        {"recording_id": "b", "title": "B", "url": "https://music.youtube.com/watch?v=b", "selected": True},
    ])
    calls = []

    def run_command(args):
        calls.append(args)
        if args[0] == "yt-dlp" and args[-1].endswith("v=b"):
            return 1
        return 0

    store.run_job(job["id"], run_command, [], "skip", "import:\n  duplicate_action: skip\n")
    saved = store.get(job["id"])
    assert saved["status"] == "done_with_failures"
    assert _beet_imports(calls)
    assert not any(args[:2] == ["beet", "remove"] for args in calls)


def test_remove_waits_for_explicit_accept(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        {"recording_id": "a", "title": "A", "url": "https://music.youtube.com/watch?v=a", "selected": True},
    ])
    calls = []

    def run_command(args):
        calls.append(args)
        return 0

    store.run_job(job["id"], run_command, ["/music/Old/Album/01 A.m4a"], "remove", "import:\n  duplicate_action: remove\n")
    assert store.get(job["id"])["status"] == "aguardando_confirmacao"
    assert not _beet_imports(calls)
    store.skip_duplicates(job["id"], run_command, "import:\n  duplicate_action: remove\n")
    assert store.get(job["id"])["status"] == "done"
    imported = _beet_imports(calls)
    assert imported
    command = imported[-1]
    config_path = command[command.index("--config") + 1]
    assert command[:4] == ["beet", "--config", config_path, "import"]
    assert command[4:7] == ["-A", "-q", "-m"]
    written = Path(config_path).read_text()
    assert "duplicate_action: skip" in written


def test_successful_download_writes_tags(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel-mbid", [{
        "recording_id": "rec-1",
        "title": "Song",
        "url": "https://music.youtube.com/watch?v=a",
        "selected": True,
        "artist": "Artist",
        "album": "Album",
        "albumartist": "Album Artist",
        "tracknumber": "1",
        "date": "2020",
    }])
    seen = []

    def write_tags(path, tags):
        seen.append((path, tags))

    store.run_job(
        job["id"],
        lambda args: 0,
        [],
        "skip",
        "import:\n  duplicate_action: skip\n",
        write_tags,
    )
    assert len(seen) == 1
    path, tags = seen[0]
    assert not path.exists()
    assert tags == {
        "artist": "Artist",
        "album": "Album",
        "albumartist": "Album Artist",
        "title": "Song",
        "tracknumber": "1",
        "date": "2020",
        "musicbrainz_albumid": "rel-mbid",
        "musicbrainz_trackid": "rec-1",
    }
