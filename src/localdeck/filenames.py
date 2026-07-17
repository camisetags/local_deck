import os
import unicodedata
from pathlib import Path

from localdeck.models import Song

MAX_FILENAME_BYTES = 255


def sanitize(value: str) -> str:
    cleaned = "".join(_safe_char(character) for character in value)
    normalized = " ".join(cleaned.split()).strip(" .")
    return normalized if normalized not in {"", ".", ".."} else "Sem título"


def safe_mp3_path(root: Path, song: Song) -> Path:
    stem = sanitize(f"{song.artist} - {song.title}")
    preferred = _path(root, stem, "")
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
    candidate = _path(root, stem, suffix)
    index = 2
    while os.path.lexists(candidate):
        candidate = _path(root, stem, f"{suffix}-{index}")
        index += 1
    return candidate


def _path(root: Path, stem: str, suffix: str) -> Path:
    trailer = f" [{suffix}].mp3" if suffix else ".mp3"
    return root / f"{_fit_stem(stem, trailer)}{trailer}"


def _fit_stem(stem: str, trailer: str) -> str:
    budget = MAX_FILENAME_BYTES - len(trailer.encode("utf-8"))
    encoded = stem.encode("utf-8")
    if len(encoded) <= budget:
        return stem
    return encoded[:budget].decode("utf-8", errors="ignore").rstrip(" .")
