from server.domain import Release

_RANK = {"album": 0, "ep": 1, "single": 2}


def _sort_key(item: Release) -> int:
    types = {value.lower() for value in item.secondary_types}
    types.add(item.primary_type.lower())
    if "compilation" in types:
        return 9
    return _RANK.get(item.primary_type.lower(), 5)


def order_releases(releases: list[Release], prefer_albums: bool) -> list[Release]:
    if not prefer_albums:
        return list(releases)
    return sorted(releases, key=_sort_key)


def _banned(item: Release) -> bool:
    types = {value.lower() for value in item.secondary_types}
    if "compilation" in types or item.primary_type.lower() == "compilation":
        return True
    return " ".join(item.artist.lower().split()) == "various artists"


def visible_releases(releases: list[Release], ban: bool) -> tuple[list[Release], bool]:
    if not ban:
        return list(releases), False
    kept = [item for item in releases if not _banned(item)]
    return kept, bool(releases) and not kept
