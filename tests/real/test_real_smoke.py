from types import SimpleNamespace

import pytest

from localdeck.media import MediaDownloader
from localdeck.services import chrome_profiles
from localdeck.library import YtDlpLibrary


@pytest.fixture
def real_services():
    return SimpleNamespace(library=YtDlpLibrary(), media=RealMedia(), profiles=chrome_profiles())


class RealMedia:
    def download(self, song, profile, root):
        from threading import Event

        return MediaDownloader().download(song, profile, root, lambda _event: None, Event())


@pytest.mark.real
def test_real_profile_lists_and_downloads_one_authorized_track(real_services, tmp_path):
    songs = real_services.library.fetch(real_services.profiles[0])
    assert songs
    output = real_services.media.download(songs[0], real_services.profiles[0], tmp_path)
    assert output.suffix == ".mp3"
