from pathlib import Path

from mutagen import MutagenError
from mutagen.id3 import ID3, TXXX
from mutagen.mp3 import MP3

LOCALDECK_TAG = "LOCALDECK_ID"


def write_localdeck_id(path: Path, song_id: str) -> None:
    audio = _audio(path)
    tags = audio.tags or ID3()
    tags.delall(f"TXXX:{LOCALDECK_TAG}")
    tags.add(TXXX(encoding=3, desc=LOCALDECK_TAG, text=[song_id]))
    tags.save(path)


def read_localdeck_id(path: Path) -> str | None:
    try:
        audio = _audio(path)
    except (OSError, MutagenError):
        return None
    return _audio_id(audio)


def _audio_id(audio: MP3) -> str | None:
    if audio.tags is None:
        return None
    frames = audio.tags.getall(f"TXXX:{LOCALDECK_TAG}")
    return _frame_id(frames)


def _audio(path: Path) -> MP3:
    audio = MP3(path, ID3=ID3)
    if audio.info.length <= 0 or audio.info.bitrate <= 0:
        raise MutagenError("MP3 sem áudio")
    return audio


def _frame_id(frames: list[TXXX]) -> str | None:
    if len(frames) != 1 or len(frames[0].text) != 1:
        return None
    value = frames[0].text[0]
    return value if isinstance(value, str) and value else None
