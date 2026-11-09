from server.domain import Release
from server.listing import order_releases, visible_releases


def release(title, primary, secondary=(), artist="Radiohead"):
    return Release("id-" + title, artist, title, "1997", primary, secondary, 1)


def test_prefer_albums_ranks_album_before_compilation():
    ordered = order_releases(
        [release("Best Of", "album", ("compilation",)), release("OK Computer", "album")],
        True,
    )
    assert [item.title for item in ordered] == ["OK Computer", "Best Of"]


def test_ban_drops_compilation_and_various_artists():
    items = [
        release("OK Computer", "album"),
        release("Best Of", "album", ("compilation",)),
        release("Hits", "album", artist="Various Artists"),
        release("Amnesiac", "ep"),
    ]
    visible, emptied = visible_releases(items, True)
    assert [item.title for item in visible] == ["OK Computer", "Amnesiac"]
    assert emptied is False


def test_ban_reports_when_every_hit_was_hidden():
    visible, emptied = visible_releases([release("Hits", "album", ("compilation",))], True)
    assert visible == []
    assert emptied is True
