import subprocess
from functools import partial
from pathlib import Path

import pytest
from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TXXX

FIXTURES = Path(__file__).parent / "fixtures"
FFMPEG_ARGS = (
    "-hide_banner",
    "-loglevel",
    "error",
    "-y",
    "-i",
    str(FIXTURES / "tone.wav"),
    "-t",
    "0.05",
    "-b:a",
    "320k",
)


def write_real_mp3(path: Path, song_id: str | None = None, *, audio: bytes) -> Path:
    path.write_bytes(audio)
    tags = _tagged_metadata(path, song_id)
    tags.save(path)
    return path


def _tagged_metadata(path: Path, song_id: str | None) -> ID3:
    tags = ID3(path)
    for frame in _metadata_frames():
        tags.add(frame)
    if song_id is not None:
        tags.add(TXXX(encoding=3, desc="LOCALDECK_ID", text=[song_id]))
    return tags


def _write_audio(path: Path) -> None:
    command = ["ffmpeg", *FFMPEG_ARGS, str(path)]
    subprocess.run(command, check=True, capture_output=True)


def _metadata_frames():
    return (
        TIT2(encoding=3, text=["Fixture title"]),
        TPE1(encoding=3, text=["Fixture artist"]),
        TALB(encoding=3, text=["Fixture album"]),
        APIC(encoding=3, mime="image/jpeg", type=3, data=(FIXTURES / "cover.jpg").read_bytes()),
    )


@pytest.fixture(scope="session")
def mp3_audio(tmp_path_factory):
    path = tmp_path_factory.mktemp("audio") / "fixture.mp3"
    _write_audio(path)
    return path.read_bytes()


@pytest.fixture
def mp3_factory(mp3_audio):
    return partial(write_real_mp3, audio=mp3_audio)
