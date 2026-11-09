import time

import server.musicbrainz as musicbrainz
from server.app import _stamp_release
from server.domain import DeejaySettings
from server.jobs import JobStore
from server.musicbrainz import release_detail, search_releases


def test_recording_hit_names_the_track_and_caps_at_ten():
    calls = []

    def get_json(url, params):
        calls.append(url)
        if url.endswith("/release"):
            return {"releases": [
                {"id": "rel-1", "title": "OK Computer", "date": "1997-05-21",
                 "primary-type": "Album", "secondary-types": [],
                 "artist-credit": [{"name": "Radiohead"}], "track-count": 12}
            ]}
        return {"recordings": [
            {"title": "Paranoid Android", "releases": [
                {"id": "rel-1", "title": "OK Computer", "date": "1997",
                 "primary-type": "Album", "secondary-types": [],
                 "artist-credit": [{"name": "Radiohead"}], "track-count": 12}
            ]}
        ]}

    settings = DeejaySettings("", True, False)
    found, emptied = search_releases("paranoid", get_json, settings)
    assert emptied is False
    assert len(found) == 1
    assert found[0].matched_track == "Paranoid Android"
    assert found[0].year == "1997"
    assert len(calls) == 2


def test_ban_empties_a_compilation_only_result():
    def get_json(url, params):
        payload = {"releases": [
            {"id": "c", "title": "Hits", "date": "2000", "primary-type": "Album",
             "secondary-types": ["Compilation"], "artist-credit": [{"name": "Various Artists"}],
             "track-count": 20}
        ]}
        return payload if url.endswith("/release") else {"recordings": []}

    found, emptied = search_releases("hits", get_json, DeejaySettings("", True, True))
    assert found == []
    assert emptied is True


def test_artist_credits_fill_a_blank_posted_artist(tmp_path):
    musicbrainz._LAST = time.monotonic()

    def get_json(url, params):
        credit = [{"name": "Radiohead"}] if "artist-credits" in params["inc"] else None
        return {
            "title": "OK Computer",
            "date": "1997-05-21",
            "artist-credit": credit,
            "media": [{"tracks": [{
                "position": 1,
                "title": "Airbag",
                "recording": {"id": "rec-1"},
                "artist-credit": credit,
            }]}],
        }

    header, tracks = release_detail("rel-1", get_json)
    assert header["artist"] == "Radiohead"
    assert tracks[0].artist == "Radiohead"
    store = JobStore(tmp_path / "jobs.json")
    job = store.create_job("rel-1", [{
        "recording_id": "rec-1",
        "title": "Airbag",
        "artist": "",
        "url": "https://music.youtube.com/watch?v=a",
        "selected": True,
    }])
    _stamp_release(store, job["id"], header, tracks)
    stamped = store.get(job["id"])["tracks"][0]
    assert stamped["artist"] == "Radiohead"
    assert stamped["albumartist"] == "Radiohead"
