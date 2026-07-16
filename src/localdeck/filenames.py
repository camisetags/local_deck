import os
import unicodedata
from pathlib import Path

from localdeck.models import Song


def sanitize(value: str) -> str:
    cleaned = "".join(_safe_char(character) for character in value)
    normalized = " ".join(cleaned.split()).strip(" .")
    return normalized if normalized not in {"", ".", ".."} else "Sem título"


def safe_mp3_path(root: Path, song: Song) -> Path:
    stem = sanitize(f"{song.artist} - {song.title}")
    preferred = root / f"{stem}.mp3"
    if not os.path.lexists(preferred):
        return preferred
    return _available_path(root, stem, _short_id(song.id))


def _safe_char(character: str) -> str:
    if character in "/:\0":
        return ""
    if unicodedata.category(character).startswith("C"):
        return " " if character.isspace() else ""
    return character


def _short_id(song_id: str) -> str:
    cleaned = "".join(character for character in song_id if character.isascii())
    alphanumeric = "".join(character for character in cleaned if character.isalnum())
    return alphanumeric[:8] or "item"


def _available_path(root: Path, stem: str, suffix: str) -> Path:
    candidate = root / f"{stem} [{suffix}].mp3"
    index = 2
    while os.path.lexists(candidate):
        candidate = root / f"{stem} [{suffix}-{index}].mp3"
        index += 1
    return candidate
