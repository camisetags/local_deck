from localdeck.models import Song


def manual_candidates(ids: set[str], songs: list[Song], completed: set[str]) -> list[Song]:
    wanted = ids - completed
    return [song for song in songs if song.id in wanted]


def incremental_candidates(songs: list[Song], completed: set[str]) -> list[Song]:
    return [song for song in songs if song.id not in completed]
