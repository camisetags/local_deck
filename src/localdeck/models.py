from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Song:
    id: str
    url: str
    title: str
    artist: str
    album: str | None = None
    thumbnail_url: str | None = None
    duration_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class ChromeProfile:
    key: str
    name: str
    path: Path


@dataclass(frozen=True, slots=True)
class PrerequisiteStatus:
    python: bool
    chrome: bool
    ffmpeg: bool
    node: bool


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    song_id: str
    phase: str
    percent: float | None


class JobItemState(StrEnum):
    QUEUED = "queued"
    ACTIVE = "active"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"
    CANCELED = "canceled"
