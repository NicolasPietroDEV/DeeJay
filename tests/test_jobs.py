import json
import threading
from pathlib import Path

import pytest
import yaml

from server.jobs import JobStore
from server.paths import inbox_dir


@pytest.fixture(autouse=True)
def _inbox_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("INBOX_DIR", str(tmp_path / "inbox"))

_SKIP = "import:\n  duplicate_action: skip\n"
_REMOVE = "import:\n  duplicate_action: remove\n"


def _track(recording_id, url="https://music.youtube.com/watch?v=a", selected=True):
    track = {"recording_id": recording_id, "title": recording_id, "selected": selected}
    if url is not None:
        track["url"] = url
    return track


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


def test_every_failed_download_skips_import(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a", "https://music.youtube.com/watch?v=a")])
    calls = []

    def run_command(args):
        calls.append(args)
        return 1

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    assert store.get(job["id"])["status"] == "failed"
    assert not _beet_imports(calls)


def test_failed_beet_import_marks_job_failed(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a")])

    def run_command(args):
        return 1 if args[0] == "beet" else 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "failed"
    assert saved["log"] == "beet import failed"


def test_confirm_delete_imports_with_pending_remove(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a")])
    calls = []

    def run_command(args):
        calls.append(args)
        return 0

    store.run_job(job["id"], run_command, ["/music/old.m4a"], "remove", _REMOVE)
    assert store.get(job["id"])["status"] == "aguardando_confirmacao"
    store.confirm_delete(job["id"], run_command, _REMOVE)
    assert store.get(job["id"])["status"] == "done"
    command = _beet_imports(calls)[-1]
    config_path = command[command.index("--config") + 1]
    assert command[:4] == ["beet", "--config", config_path, "import"]
    assert command[4:7] == ["-A", "-q", "-m"]
    written = Path(config_path).read_text()
    loaded = yaml.safe_load(written)["import"]
    assert loaded["duplicate_action"] == "remove"
    assert loaded["incremental"] is False
    assert loaded["duplicate_keys"]["album"].split() == ["albumartist", "album", "mb_albumid"]
    assert not any(args[0] == "beet" and "remove" in args for args in calls)


def test_confirm_after_failed_download_is_done_with_failures(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    calls = []

    def run_command(args):
        calls.append(args)
        if args[0] == "yt-dlp" and args[-1].endswith("v=b"):
            return 1
        return 0

    store.run_job(job["id"], run_command, ["/music/old.m4a"], "remove", _REMOVE)
    assert store.get(job["id"])["status"] == "aguardando_confirmacao"
    assert not _beet_imports(calls)
    store.confirm_delete(job["id"], run_command, _REMOVE)
    saved = store.get(job["id"])
    assert saved["status"] == "done_with_failures"
    assert {track["recording_id"]: track["state"] for track in saved["tracks"]} == {
        "a": "downloaded",
        "b": "failed",
    }


def test_skip_and_retry_keep_a_failed_download(tmp_path: Path):
    def partial(args):
        if args[0] == "yt-dlp" and args[-1].endswith("v=b"):
            return 1
        return 0

    paused = JobStore(tmp_path / "paused.json")
    job = paused.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    paused.run_job(job["id"], partial, ["/music/old.m4a"], "remove", _REMOVE)
    paused.skip_duplicates(job["id"], partial, _REMOVE)
    assert paused.get(job["id"])["status"] == "done_with_failures"

    imported = JobStore(tmp_path / "imported.json")
    job = imported.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    imported.run_job(job["id"], partial, [], "skip", _SKIP)
    imported.retry_import(job["id"], partial, _SKIP)
    assert imported.get(job["id"])["status"] == "done_with_failures"


def test_failed_download_does_not_write_tags(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    seen = []

    def run_command(args):
        if args[0] == "yt-dlp" and args[-1].endswith("v=b"):
            return 1
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP, lambda path, tags: seen.append(path))
    assert [path.name for path in seen] == ["a.%(ext)s"]


def test_skipped_tracks_are_not_downloaded(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a", selected=False),
        _track("b", url=None),
        _track("c", "https://music.youtube.com/watch?v=c"),
    ])
    calls = []

    def run_command(args):
        calls.append(args)
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert [track["state"] for track in saved["tracks"]] == ["skipped", "skipped", "downloaded"]
    downloads = [args for args in calls if args[0] == "yt-dlp"]
    assert len(downloads) == 1
    assert downloads[0][-1].endswith("v=c")


def test_warnings_for_active_job_and_incomplete_catalog(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    assert store.warnings(False) == [
        "A catalogação inicial do beets ainda não terminou. A checagem de duplicata pode estar incompleta."
    ]
    store.create_job("rel", [])
    assert store.warnings(True) == [
        "Já existe um processo em andamento. Este também vai rodar."
    ]


def test_retry_track_downloads_only_the_failed_track_and_reimports(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    folder = inbox_dir() / job["id"]
    attempts = []

    def run_command(args):
        if args[0] == "yt-dlp":
            attempts.append(args[-1])
            if args[-1].endswith("v=b"):
                return 1
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "a.opus").write_bytes(b"audio")
            return 0
        for path in folder.glob("*.opus"):
            path.unlink()
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    assert store.get(job["id"])["status"] == "done_with_failures"

    def retry_command(args):
        if args[0] == "yt-dlp":
            attempts.append(args[-1])
            (folder / "b.opus").write_bytes(b"audio")
            return 0
        for path in folder.glob("*.opus"):
            path.unlink()
        return 0

    store.retry_track(job["id"], "b", retry_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "done"
    assert {track["recording_id"]: track["state"] for track in saved["tracks"]} == {
        "a": "downloaded",
        "b": "downloaded",
    }
    assert attempts == [
        "https://music.youtube.com/watch?v=a",
        "https://music.youtube.com/watch?v=b",
        "https://music.youtube.com/watch?v=b",
    ]


def test_retry_track_reports_a_second_failure_without_reimport(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a")])

    store.run_job(job["id"], lambda args: 1, [], "skip", _SKIP)
    calls = []

    def retry(args):
        calls.append(args)
        return 1

    store.retry_track(job["id"], "a", retry, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "failed"
    assert [args[0] for args in calls] == ["yt-dlp"]


def test_mark_interrupted_resets_unfinished_track_states(tmp_path: Path):
    path = tmp_path / "jobs.json"
    store = JobStore(path)
    job = store.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    job["status"] = "downloading"
    job["tracks"][0]["state"] = "downloaded"
    job["tracks"][1]["state"] = "downloading"
    store._replace(job)
    store.mark_interrupted()
    saved = store.get(job["id"])
    assert saved["status"] == "interrupted"
    assert [track["state"] for track in saved["tracks"]] == ["downloaded", "failed"]
    assert "Interrompido" in saved["tracks"][1]["error"]
    store.retry_import(job["id"], lambda args: 0, _SKIP)
    assert store.get(job["id"])["status"] in {"done", "failed"}


def test_mark_interrupted_stops_only_active_jobs(tmp_path: Path):
    path = tmp_path / "jobs.json"
    store = JobStore(path)
    statuses = ["queued", "downloading", "aguardando_confirmacao", "importing", "done"]
    for _ in statuses:
        store.create_job("rel", [])
    jobs = json.loads(path.read_text())
    for job, status in zip(jobs, statuses):
        job["status"] = status
    path.write_text(json.dumps(jobs))
    store.mark_interrupted()
    assert [job["status"] for job in json.loads(path.read_text())] == [
        "interrupted",
        "interrupted",
        "interrupted",
        "interrupted",
        "done",
    ]


def test_merge_and_upgrade_pause_like_remove(tmp_path: Path):
    for action in ("merge", "upgrade"):
        store = JobStore(tmp_path / f"{action}.json")
        job = store.create_job("rel", [_track("a")])
        calls = []

        def run_command(args, calls=calls):
            calls.append(args)
            return 0

        store.run_job(job["id"], run_command, ["/music/old.m4a"], action, _REMOVE)
        assert store.get(job["id"])["status"] == "aguardando_confirmacao"
        assert not _beet_imports(calls)

    store = JobStore(tmp_path / "empty.json")
    job = store.create_job("rel", [_track("a")])
    calls = []

    def run_empty(args):
        calls.append(args)
        return 0

    store.run_job(job["id"], run_empty, [], "remove", _REMOVE)
    assert store.get(job["id"])["status"] == "done"
    assert _beet_imports(calls)


def test_downloads_land_in_inbox_dir(tmp_path: Path):
    store = JobStore(tmp_path / "beets" / "jobs.json")
    job = store.create_job("rel", [_track("a")])
    store.run_job(job["id"], lambda args: 0, [], "skip", _SKIP)
    assert (inbox_dir() / job["id"]).is_dir()
    assert not (store.path.parent / "inbox").exists()


def test_confirmation_includes_folder_the_deletion_would_empty(tmp_path: Path):
    library = tmp_path / "Album"
    library.mkdir()
    track = library / "only.m4a"
    track.write_bytes(b"audio")
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a")])
    store.run_job(job["id"], lambda args: 0, [str(track)], "remove", _REMOVE)
    assert track.is_file()
    assert str(library) in store.get(job["id"])["deletion"]


def test_concurrent_create_job_keeps_distinct_ids(tmp_path):
    store = JobStore(tmp_path / "jobs.json")
    count = 8
    barrier = threading.Barrier(count)

    def work():
        barrier.wait()
        store.create_job("rel", [])

    threads = [threading.Thread(target=work) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    jobs = store.list_jobs()
    assert len(jobs) == count
    assert len({job["id"] for job in jobs}) == count


def test_create_job_defaults_blank_release_names(tmp_path):
    job = JobStore(tmp_path / "jobs.json").create_job("rel", [])
    assert job["title"] == ""
    assert job["artist"] == ""


def _leave_audio(job_id: str, names: list[str]) -> list[Path]:
    folder = inbox_dir() / job_id
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in names:
        path = folder / name
        path.write_bytes(b"audio")
        paths.append(path)
    return paths


def test_import_that_leaves_every_file_fails_and_retry_can_finish(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a"), _track("b")])
    files = _leave_audio(job["id"], ["a.opus", "b.opus"])
    folder = files[0].parent

    def run_command(args):
        run_command.last_stderr = "\n".join(f"old {index}" for index in range(8)) + "\nfound duplicates: [342]\n"
        run_command.last_stdout = "beet stdout\n"
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "failed"
    assert saved["log"].startswith(f"Nada foi importado. Os arquivos continuam em {folder}.")
    assert "found duplicates: [342]" in saved["log"]
    assert "beet stdout" in saved["log"]
    assert "old 0" not in saved["log"]
    assert all(path.is_file() for path in files)

    def retry_command(args):
        if args[0] == "beet":
            for path in files:
                path.unlink()
        return 0

    store.retry_import(job["id"], retry_command, _SKIP)
    assert store.get(job["id"])["status"] == "done"
    assert not any(path.exists() for path in files)


def test_import_that_moves_some_files_is_done_with_failures(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a"), _track("b")])
    files = _leave_audio(job["id"], ["a.opus", "b.opus"])

    def run_command(args):
        if args[0] == "beet":
            files[0].unlink()
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "done_with_failures"
    assert saved["log"].startswith(f"Alguns arquivos não foram importados. Os que sobraram continuam em {files[0].parent}.")
    assert files[1].is_file()
    assert not files[0].exists()


def test_import_that_moves_every_file_is_done(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a"), _track("b")])
    files = _leave_audio(job["id"], ["a.opus", "b.opus"])

    def run_command(args):
        if args[0] == "beet":
            for path in files:
                path.unlink()
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "done"
    assert saved["log"] == ""
    assert not any(path.exists() for path in files)


def test_unmoved_file_after_a_failed_download_is_not_partial_success(tmp_path: Path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [
        _track("a", "https://music.youtube.com/watch?v=a"),
        _track("b", "https://music.youtube.com/watch?v=b"),
    ])
    folder = inbox_dir() / job["id"]

    def run_command(args):
        if args[0] == "yt-dlp" and args[-1].endswith("v=a"):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "a.opus").write_bytes(b"audio")
            return 0
        if args[0] == "yt-dlp":
            return 1
        return 0

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["status"] == "failed"
    assert saved["log"].startswith(f"Nada foi importado. Os arquivos continuam em {folder}.")
    assert (folder / "a.opus").is_file()


def test_failed_track_stores_stderr_line_and_all_failed_log(tmp_path):
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel", [_track("a")], title="OK Computer", artist="Radiohead")
    line = "X" * 250

    def run_command(args):
        run_command.last_stderr = f"WARNING: retrying\n{line}\n"
        return 1

    store.run_job(job["id"], run_command, [], "skip", _SKIP)
    saved = store.get(job["id"])
    assert saved["title"] == "OK Computer"
    assert saved["artist"] == "Radiohead"
    assert saved["status"] == "failed"
    assert saved["tracks"][0]["error"] == "X" * 200
    assert saved["log"] == "X" * 200
