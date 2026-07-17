import errno
import os
from pathlib import Path
from threading import Event

import pytest
from mutagen.id3 import ID3
from mutagen.mp3 import MP3
from yt_dlp.utils import DownloadError

from localdeck.media import (
    DownloadCanceled,
    MediaDownloadError,
    MediaDownloader,
    build_options,
    normalize_progress,
)
from localdeck.library import NetworkUnavailable, ProviderAuthChanged, SessionExpired
from localdeck.models import ChromeProfile, Song

SONG = Song("song-1", "https://example.test/song-1", "Faixa", "Artista")
DOWNLOAD_PROGRESS = {
    "status": "downloading",
    "downloaded_bytes": 25,
    "total_bytes": 100,
    "info_dict": {"id": "song-1"},
}


def test_download_options_request_mp3_320_with_tags(tmp_path):
    profile = ChromeProfile("Default", "Pessoal", Path("/chrome/Default"))
    options = build_options(profile, tmp_path, lambda event: None, Event())
    processors = {item["key"]: item for item in options["postprocessors"]}
    assert processors["FFmpegExtractAudio"]["preferredquality"] == "320"
    assert {"FFmpegMetadata", "EmbedThumbnail"} <= processors.keys()


def test_download_options_enable_node_challenge_solver(tmp_path):
    options = build_options(_profile(), tmp_path, lambda event: None, Event())
    assert options["js_runtimes"] == {"node": {}}


def test_download_options_do_not_share_node_runtime_config(tmp_path):
    first = build_options(_profile(), tmp_path, lambda event: None, Event())
    first["js_runtimes"]["node"]["path"] = "/mutated"
    second = build_options(_profile(), tmp_path, lambda event: None, Event())
    assert second["js_runtimes"] == {"node": {}}


def test_progress_is_normalized_from_download_bytes():
    event = normalize_progress(DOWNLOAD_PROGRESS)
    assert (event.song_id, event.phase, event.percent) == ("song-1", "downloading", 25.0)


def test_progress_hook_emits_normalized_event(tmp_path):
    received = []
    options = build_options(_profile(), tmp_path, received.append, Event())
    options["progress_hooks"][0]({"status": "finished", "info_dict": {"id": "song-1"}})
    assert received == [normalize_progress({"status": "finished", "info_dict": {"id": "song-1"}})]


def test_progress_hook_raises_when_canceled(tmp_path):
    cancel = Event()
    cancel.set()
    hook = build_options(_profile(), tmp_path, lambda event: None, cancel)["progress_hooks"][0]
    with pytest.raises(DownloadCanceled, match="cancelado pelo usuário"):
        hook({"status": "downloading", "info_dict": {"id": "song-1"}})


def test_postprocessor_hook_raises_when_canceled(tmp_path):
    cancel = Event()
    cancel.set()
    options = build_options(_profile(), tmp_path, lambda event: None, cancel)
    with pytest.raises(DownloadCanceled, match="cancelado pelo usuário"):
        options["postprocessor_hooks"][0]({"status": "started"})


def test_downloader_publishes_mp3_and_cleans_temporary_directory(tmp_path, mp3_factory):
    fake = FakeYdl(_write_mp3(mp3_factory))
    result = MediaDownloader(fake).download(SONG, _profile(), tmp_path, lambda event: None, Event())
    assert result.name == "Artista - Faixa.mp3"
    assert round(MP3(result).info.bitrate / 1000) == 320
    assert ID3(result).getall("TXXX:LOCALDECK_ID")[0].text == ["song-1"]
    assert list(tmp_path.iterdir()) == [result]


def test_downloader_never_overwrites_existing_file(tmp_path, mp3_factory):
    existing = tmp_path / "Artista - Faixa.mp3"
    existing.write_bytes(b"original")
    downloader = MediaDownloader(FakeYdl(_write_mp3(mp3_factory)))
    result = downloader.download(SONG, _profile(), tmp_path, lambda event: None, Event())
    assert existing.read_bytes() == b"original"
    assert result.name == "Artista - Faixa [song1].mp3"


def test_downloader_syncs_tagged_source_and_final_before_return(tmp_path, monkeypatch, mp3_factory):
    events = []
    _record_publish_order(monkeypatch, events)
    MediaDownloader(FakeYdl(_write_mp3(mp3_factory))).download(
        SONG, _profile(), tmp_path, lambda event: None, Event()
    )
    assert events == ["file:source", "link", "file:final", "directory"]


def test_downloader_cleans_partial_after_failure_without_leaking_details(tmp_path):
    with pytest.raises(MediaDownloadError) as caught:
        MediaDownloader(FakeYdl(_write_partial_then_fail)).download(
            SONG, _profile(), tmp_path, lambda event: None, Event()
        )
    assert list(tmp_path.iterdir()) == []
    assert "download failed" not in str(caught.value)


def test_downloader_preserves_disk_full(tmp_path):
    downloader = MediaDownloader(FakeYdl(_raising_os_error()))
    with pytest.raises(OSError) as caught:
        downloader.download(SONG, _profile(), tmp_path, lambda event: None, Event())
    assert caught.value.errno == errno.ENOSPC


def test_downloader_preserves_disk_full_from_download_error_exc_info(tmp_path):
    disk_full = OSError(errno.ENOSPC, "secret path")
    wrapped = DownloadError("download failed", (OSError, disk_full, None))
    with pytest.raises(OSError) as caught:
        _download(MediaDownloader(FakeYdl(_raising_error(wrapped))), tmp_path, Event())
    assert caught.value is disk_full


def test_downloader_preserves_wrapped_cancellation_with_cycle(tmp_path):
    canceled = DownloadCanceled("cancelado pelo usuário")
    wrapped = DownloadError("download failed", (DownloadCanceled, canceled, None))
    wrapped.__cause__ = wrapped
    with pytest.raises(DownloadCanceled) as caught:
        _download(MediaDownloader(FakeYdl(_raising_error(wrapped))), tmp_path, Event())
    assert caught.value is canceled


def test_downloader_rejects_missing_mp3_and_leaves_no_final_file(tmp_path):
    with pytest.raises(MediaDownloadError, match="MP3 não foi produzido"):
        MediaDownloader(FakeYdl(lambda _options, _urls: None)).download(
            SONG, _profile(), tmp_path, lambda event: None, Event()
        )
    assert list(tmp_path.iterdir()) == []


def test_downloader_cancellation_cleans_partial_file(tmp_path):
    cancel = Event()
    with pytest.raises(DownloadCanceled):
        MediaDownloader(FakeYdl(_canceling_action(cancel))).download(
            SONG, _profile(), tmp_path, lambda event: None, cancel
        )
    assert list(tmp_path.iterdir()) == []


def test_downloader_cancels_after_last_hook_without_publishing(tmp_path, mp3_factory):
    cancel = Event()
    downloader = MediaDownloader(FakeYdl(_cancel_after_mp3(cancel, mp3_factory)))
    with pytest.raises(DownloadCanceled):
        _download(downloader, tmp_path, cancel)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Sign in again; cookie expired", SessionExpired),
        ("YouTube now requires a PO Token", ProviderAuthChanged),
        ("Unable to download webpage: timed out", NetworkUnavailable),
    ],
)
def test_downloader_classifies_yt_dlp_failures_without_details(tmp_path, message, expected):
    downloader = MediaDownloader(FakeYdl(_raising(message)))
    with pytest.raises(expected) as caught:
        downloader.download(SONG, _profile(), tmp_path, lambda event: None, Event())
    assert message not in str(caught.value)


class FakeYdl:
    def __init__(self, action):
        self.action = action

    def __call__(self, options):
        self.options = options
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def download(self, urls):
        self.action(self.options, urls)


def _write_mp3(writer):
    def action(options, _urls):
        writer(_mp3_output(options))

    return action


def _mp3_output(options):
    return Path(options["outtmpl"].replace("%(id)s.%(ext)s", "song-1.mp3"))


def _write_partial_then_fail(options, _urls):
    _write_partial(options)
    raise RuntimeError("download failed")


def _write_partial(options):
    output = Path(options["outtmpl"].replace("%(id)s.%(ext)s", "song-1.part"))
    output.write_bytes(b"partial")


def _canceling_action(cancel):
    def action(options, _urls):
        _write_partial(options)
        cancel.set()
        options["progress_hooks"][0]({"status": "downloading"})

    return action


def _cancel_after_mp3(cancel, writer):
    def action(options, _urls):
        writer(_mp3_output(options))
        cancel.set()

    return action


def _raising(message):
    def action(_options, _urls):
        raise RuntimeError(message)

    return action


def _raising_error(error):
    def action(_options, _urls):
        raise error

    return action


def _raising_os_error():
    def action(_options, _urls):
        raise OSError(errno.ENOSPC, "secret path")

    return action


def _download(downloader, root, cancel):
    return downloader.download(SONG, _profile(), root, lambda event: None, cancel)


def _profile():
    return ChromeProfile("Default", "Pessoal", Path("/chrome/Default"))


def _record_publish_order(monkeypatch, events):
    link = os.link
    monkeypatch.setattr("localdeck.media._sync_file", _sync_event(events), raising=False)
    monkeypatch.setattr(
        "localdeck.media._sync_directory", lambda _path: events.append("directory"), raising=False
    )
    monkeypatch.setattr("localdeck.media.os.link", _link_event(link, events))


def _sync_event(events):
    return lambda path: events.append("file:source" if path.name == "song-1.mp3" else "file:final")


def _link_event(link, events):
    def record(source, target):
        events.append("link")
        return link(source, target)

    return record
