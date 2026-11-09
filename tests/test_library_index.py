from server.library_index import already_in_library, mark_cataloged
from server.domain import Release


def test_recording_id_wins_over_title():
    lines = [
        "mb_trackid:abc\t/music/Radiohead/OK Computer/02 Paranoid Android.m4a",
        "Radiohead\tParanoid Android\t/music/other.m4a",
    ]
    assert already_in_library(lines, "abc", "Someone", "Else").endswith("Paranoid Android.m4a")
    assert already_in_library(lines, "", "Radiohead", "Paranoid Android").endswith("other.m4a")
    assert already_in_library(lines, "", "Radiohead", "Climbing Up the Walls") is None


def test_mark_cataloged_uses_album_id():
    release = Release("rel-1", "Radiohead", "OK Computer", "1997", "album", (), 12)
    marked = mark_cataloged([release], {"rel-1"})
    assert marked[0].already_cataloged is True
