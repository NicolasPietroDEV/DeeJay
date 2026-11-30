import pytest
import time

import server.musicbrainz as musicbrainz
from server.app import _stamp_release
from server.domain import DeejaySettings
from server.jobs import JobStore
from server.musicbrainz import release_detail, search_releases


def test_recording_hit_names_the_track_and_caps_at_ten():
    calls = []

    def get_json(url, params):
        calls.append((url, params["limit"]))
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
    assert calls == [
        ("https://musicbrainz.org/ws/2/release", 25),
        ("https://musicbrainz.org/ws/2/recording", 25),
    ]


def test_artist_track_and_album_query_those_fields_and_keep_the_album():
    calls = []

    def get_json(url, params):
        calls.append((url, params["query"], params["limit"]))
        if url.endswith("/release"):
            return {"releases": [
                {"id": "ok", "title": "OK Computer", "date": "1997-05-21", "status": "Official",
                 "artist-credit": [{"name": "Radiohead"}], "track-count": 12,
                 "release-group": {"primary-type": "Album"}},
                {"id": "ok-jp", "title": "OK Computer", "date": "1997-06-01", "status": "Official",
                 "artist-credit": [{"name": "Radiohead"}], "track-count": 12,
                 "release-group": {"primary-type": "Album"}},
            ]}
        return {"recordings": [{
            "title": "Paranoid Android",
            "releases": [
                {"id": "comp", "title": "10 Years Later", "status": "Official",
                 "artist-credit": [{"name": "Various Artists"}], "track-count": 12,
                 "release-group": {"primary-type": "Album", "secondary-types": ["Compilation"]}},
                {"id": "ok", "title": "OK Computer", "status": "Official",
                 "artist-credit": [{"name": "Radiohead"}], "track-count": 12,
                 "release-group": {"primary-type": "Album"}},
            ],
        }]}

    musicbrainz._LAST = 0
    found, emptied = search_releases(
        "", get_json, DeejaySettings("", True, False),
        artist="Radiohead", track="Paranoid Android", album="OK Computer",
    )
    assert calls == [
        ("https://musicbrainz.org/ws/2/release", 'artist:"Radiohead" AND release:"OK Computer"', 25),
        (
            "https://musicbrainz.org/ws/2/recording",
            'artist:"Radiohead" AND recording:"Paranoid Android" AND release:"OK Computer"',
            25,
        ),
    ]
    assert [item.mbid for item in found] == ["ok"]
    assert found[0].matched_track == "Paranoid Android"
    assert found[0].artist == "Radiohead"
    assert found[0].primary_type == "album"
    assert emptied is False


def test_artist_alone_searches_releases_by_artist():
    calls = []

    def get_json(url, params):
        calls.append((url, params["query"], params["limit"]))
        return {"releases": []}

    musicbrainz._LAST = 0
    found, emptied = search_releases("", get_json, DeejaySettings("", True, False), artist="Radiohead")
    assert calls == [("https://musicbrainz.org/ws/2/release", 'artist:"Radiohead"', 25)]
    assert found == []
    assert emptied is False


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


def test_duplicate_editions_keep_official_then_earliest_date():
    def get_json(url, params):
        assert params["limit"] == 25
        if url.endswith("/recording"):
            return {"recordings": [{
                "title": "Paranoid Android",
                "releases": [{
                    "id": "boot", "title": "OK Computer", "date": "1996-01-01", "status": "Bootleg",
                    "artist-credit": [{"name": "Radiohead"}], "track-count": 40, "primary-type": "Album",
                }],
            }]}
        return {"releases": [
            {"id": "boot", "title": "OK Computer", "date": "1996-01-01", "status": "Bootleg",
             "artist-credit": [{"name": "Radiohead"}], "track-count": 40, "primary-type": "Album"},
            {"id": "nodate", "title": "OK Computer", "date": "", "status": "Official",
             "artist-credit": [{"name": "Radiohead"}], "track-count": 99, "primary-type": "Album"},
            {"id": "later", "title": "OK Computer", "date": "1997-12-01", "status": "Official",
             "artist-credit": [{"name": "Radiohead"}], "track-count": 30, "primary-type": "Album"},
            {"id": "early", "title": "  ok   computer ", "date": "1997-05-21", "status": "Official",
             "artist-credit": [{"name": " radiohead "}], "track-count": 8, "primary-type": "Album"},
            {"id": "bends-short", "title": "The Bends", "date": "1995-03-01", "status": "Official",
             "artist-credit": [{"name": "Radiohead"}], "track-count": 8, "primary-type": "Album"},
            {"id": "bends-long", "title": "The Bends", "date": "1995-03-01", "status": "Official",
             "artist-credit": [{"name": "Radiohead"}], "track-count": 12, "primary-type": "Album"},
        ]}

    musicbrainz._LAST = time.monotonic()
    found, emptied = search_releases("radiohead", get_json, DeejaySettings("", True, False))
    assert emptied is False
    assert [item.mbid for item in found] == ["early", "bends-long"]
    assert found[0].status == "Official"
    assert found[0].date == "1997-05-21"
    assert found[0].matched_track == "Paranoid Android"
    assert found[1].track_count == 12


def test_one_failed_search_endpoint_keeps_the_other_results():
    def get_json(url, params):
        if url.endswith("/release"):
            raise RuntimeError("busy")
        return {"recordings": [{
            "title": "Paranoid Android",
            "releases": [{
                "id": "ok", "title": "OK Computer", "date": "1997-05-21", "status": "Official",
                "artist-credit": [{"name": "Radiohead"}], "track-count": 12,
                "release-group": {"primary-type": "Album"},
            }],
        }]}

    musicbrainz._LAST = 0
    found, emptied = search_releases("paranoid", get_json, DeejaySettings("", True, False))
    assert [item.mbid for item in found] == ["ok"]
    assert found[0].matched_track == "Paranoid Android"
    assert emptied is False


def test_both_search_endpoints_failing_raises():
    def get_json(url, params):
        raise RuntimeError("busy")

    musicbrainz._LAST = 0
    with pytest.raises(RuntimeError, match="busy"):
        search_releases("paranoid", get_json, DeejaySettings("", True, False))
