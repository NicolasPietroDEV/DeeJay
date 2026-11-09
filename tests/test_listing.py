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


def test_without_prefer_albums_keeps_incoming_order():
    ordered = order_releases(
        [release("Best Of", "album", ("compilation",)), release("OK Computer", "album")],
        False,
    )
    assert [item.title for item in ordered] == ["Best Of", "OK Computer"]


def test_without_ban_returns_every_release():
    items = [
        release("Best Of", "album", ("compilation",)),
        release("Hits", "album", artist="Various Artists"),
    ]
    visible, emptied = visible_releases(items, False)
    assert [item.title for item in visible] == ["Best Of", "Hits"]
    assert emptied is False


def test_ban_on_empty_list_is_not_emptied():
    assert visible_releases([], True) == ([], False)


def test_album_ranks_before_ep_before_single_before_unknown():
    ordered = order_releases(
        [
            release("Other", "broadcast"),
            release("Single", "single"),
            release("EP", "ep"),
            release("Album", "album"),
        ],
        True,
    )
    assert [item.title for item in ordered] == ["Album", "EP", "Single", "Other"]


def test_primary_compilation_is_hidden_when_banned():
    visible, emptied = visible_releases(
        [release("OK Computer", "album"), release("Best Of", "compilation")],
        True,
    )
    assert [item.title for item in visible] == ["OK Computer"]
    assert emptied is False


def test_soundtrack_and_live_stay_visible_when_banned():
    items = [
        release("Soundtrack", "album", ("soundtrack",)),
        release("Live Album", "album", ("live",)),
    ]
    visible, emptied = visible_releases(items, True)
    assert [item.title for item in visible] == ["Soundtrack", "Live Album"]
    assert emptied is False
