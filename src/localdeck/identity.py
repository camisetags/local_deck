from pathlib import Path

from mutagen import MutagenError
from mutagen.id3 import ID3, ID3NoHeaderError, TXXX

LOCALDECK_TAG = "LOCALDECK_ID"


def write_localdeck_id(path: Path, song_id: str) -> None:
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    tags.delall(f"TXXX:{LOCALDECK_TAG}")
    tags.add(TXXX(encoding=3, desc=LOCALDECK_TAG, text=[song_id]))
    tags.save(path)


def read_localdeck_id(path: Path) -> str | None:
    try:
        frames = ID3(path).getall(f"TXXX:{LOCALDECK_TAG}")
    except (OSError, MutagenError):
        return None
    return _frame_id(frames)


def _frame_id(frames: list[TXXX]) -> str | None:
    if len(frames) != 1 or len(frames[0].text) != 1:
        return None
    value = frames[0].text[0]
    return value if isinstance(value, str) and value else None
