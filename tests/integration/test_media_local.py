from pathlib import Path
from threading import Event

import pytest
from mutagen.easyid3 import EasyID3
from mutagen.id3 import APIC, ID3
from mutagen.mp3 import MP3
from yt_dlp import YoutubeDL
from yt_dlp.extractor.common import InfoExtractor

from localdeck.media import MediaDownloader
from localdeck.models import ChromeProfile, Song

FIXTURES = Path(__file__).parents[1] / "fixtures"
LOCAL_SONG = Song("fixture", "fixture:fixture", "Faixa de teste", "LocalDeck", "Fixture")
FIXTURE_METADATA = {
    "title": "Faixa de teste",
    "track": "Faixa de teste",
    "artist": "LocalDeck",
    "album": "Fixture",
    "ext": "wav",
}
EXPECTED_EASY_TAGS = (["Faixa de teste"], ["LocalDeck"], ["Fixture"])


def _fixture_info(song_id):
    return {
        **FIXTURE_METADATA,
        "id": song_id,
        "url": (FIXTURES / "tone.wav").as_uri(),
        "thumbnail": (FIXTURES / "cover.jpg").as_uri(),
    }


class FixtureIE(InfoExtractor):
    _VALID_URL = r"fixture:(?P<id>.+)"

    def _real_extract(self, url):
        return _fixture_info(self._match_id(url))


class LocalYoutubeDL(YoutubeDL):
    def __init__(self, options):
        local = {**options, "enable_file_urls": True, "noprogress": True}
        local.pop("cookiesfrombrowser")
        super().__init__(local, auto_init=False)
        self.add_info_extractor(FixtureIE())
        self.add_default_info_extractors()


@pytest.fixture
def local_mp3(tmp_path):
    profile = ChromeProfile("fixture", "Fixture", tmp_path)
    downloader = MediaDownloader(LocalYoutubeDL)
    return downloader.download(LOCAL_SONG, profile, tmp_path, lambda event: None, Event())


def test_local_mp3_has_bitrate_and_tags(local_mp3):
    audio = MP3(local_mp3, ID3=EasyID3)
    assert round(audio.info.bitrate / 1000) == 320
    assert audio["title"] == ["Faixa de teste"]
    assert audio["artist"] == ["LocalDeck"]
    assert audio["album"] == ["Fixture"]


def test_local_mp3_has_embedded_cover(local_mp3):
    tags = ID3(local_mp3)
    assert any(isinstance(frame, APIC) for frame in tags.values())


def test_local_mp3_preserves_metadata_cover_and_adds_stable_id(local_mp3):
    easy, tags = MP3(local_mp3, ID3=EasyID3), ID3(local_mp3)
    assert (easy["title"], easy["artist"], easy["album"]) == EXPECTED_EASY_TAGS
    assert any(isinstance(frame, APIC) for frame in tags.values())
    assert tags.getall("TXXX:LOCALDECK_ID")[0].text == ["fixture"]
