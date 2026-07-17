import errno
import os
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any

from yt_dlp import YoutubeDL

from localdeck.filenames import safe_mp3_path
from localdeck.identity import write_localdeck_id
from localdeck.models import ProgressEvent, Song
from localdeck.provider_errors import exception_chain, translated_error

POSTPROCESSORS = [
    {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"},
    {"key": "FFmpegMetadata", "add_metadata": True},
    {"key": "EmbedThumbnail", "already_have_thumbnail": False},
]
BASE_OPTIONS = {
    "format": "bestaudio/best",
    "writethumbnail": True,
    "overwrites": False,
    "postprocessors": POSTPROCESSORS,
    "quiet": True,
}
ProgressCallback = Callable[[ProgressEvent], None]
YtDlpHook = Callable[[dict[str, Any]], None]


class DownloadCanceled(RuntimeError):
    pass


class MediaDownloadError(RuntimeError):
    pass


def _percent(data: dict[str, Any]) -> float | None:
    total = data.get("total_bytes") or data.get("total_bytes_estimate")
    if data.get("status") == "finished":
        return 100.0
    return round(data.get("downloaded_bytes", 0) * 100 / total, 2) if total else None


def normalize_progress(data: dict[str, Any]) -> ProgressEvent:
    song_id = str(data.get("info_dict", {}).get("id", ""))
    phase = "processing" if data.get("status") == "finished" else "downloading"
    return ProgressEvent(song_id, phase, _percent(data))


def _check_canceled(cancel: Event) -> None:
    if cancel.is_set():
        raise DownloadCanceled("cancelado pelo usuário")


def _progress_hook(callback: ProgressCallback, cancel: Event) -> YtDlpHook:
    def hook(data: dict[str, Any]) -> None:
        _check_canceled(cancel)
        callback(normalize_progress(data))

    return hook


def _cancel_hook(cancel: Event) -> YtDlpHook:
    def hook(_data: dict[str, Any]) -> None:
        _check_canceled(cancel)

    return hook


def build_options(profile, temp, callback, cancel) -> dict[str, Any]:
    options = {**BASE_OPTIONS, "outtmpl": str(temp / "%(id)s.%(ext)s")}
    options["js_runtimes"] = {"node": {}}
    options["cookiesfrombrowser"] = ("chrome", str(profile.path), None, None)
    options["progress_hooks"] = [_progress_hook(callback, cancel)]
    options["postprocessor_hooks"] = [_cancel_hook(cancel)]
    return options


def _claim(source: Path, target: Path) -> bool:
    if not _link(source, target):
        return False
    _sync_file(target)
    _sync_directory(target.parent)
    source.unlink()
    return True


def _link(source: Path, target: Path) -> bool:
    try:
        os.link(source, target)
    except FileExistsError:
        return False
    return True


def _publish(source: Path, root: Path, song: Song) -> Path:
    while True:
        target = safe_mp3_path(root, song)
        if _claim(source, target):
            return target


def _mp3(temp: Path) -> Path:
    source = next(temp.glob("*.mp3"), None)
    if source is None:
        raise MediaDownloadError("MP3 não foi produzido")
    return source


def _prepared_mp3(temp: Path, song: Song) -> Path:
    source = _mp3(temp)
    write_localdeck_id(source, song.id)
    _sync_file(source)
    return source


def _sync_file(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _sync_directory(path: Path) -> None:
    _sync_file(path)


class MediaDownloader:
    def __init__(self, factory: Callable[..., Any] = YoutubeDL) -> None:
        self._factory = factory

    def _run(self, song, profile, temp, callback, cancel) -> None:
        _check_canceled(cancel)
        try:
            with self._factory(build_options(profile, temp, callback, cancel)) as ydl:
                ydl.download([song.url])
        except Exception as error:
            _raise_download_error(error)

    def download(self, song, profile, root, on_progress, cancel) -> Path:
        with TemporaryDirectory(dir=root) as directory:
            temp = Path(directory)
            self._run(song, profile, temp, on_progress, cancel)
            _check_canceled(cancel)
            return _publish(_prepared_mp3(temp, song), root, song)


def _raise_download_error(error: Exception) -> None:
    preserved = _preserved_error(exception_chain(error))
    if preserved is not None:
        raise preserved
    raise translated_error(error, MediaDownloadError) from None


def _preserved_error(errors) -> Exception | None:
    for error in errors:
        if isinstance(error, DownloadCanceled) or _is_disk_full(error):
            return error
    return None


def _is_disk_full(error: Exception) -> bool:
    return isinstance(error, OSError) and error.errno == errno.ENOSPC
