import asyncio
import errno
import json
import os
from pathlib import Path
from threading import Event, Lock

import pytest
from mutagen.id3 import APIC, ID3, TXXX
from mutagen.mp3 import MP3
from yt_dlp.utils import DownloadError

from localdeck.history import History
from localdeck.jobs import DownloadContext, JobManager
from localdeck.library import NetworkUnavailable, ProviderAuthChanged, SessionExpired
from localdeck.media import DownloadCanceled
from localdeck.models import ChromeProfile, ProgressEvent, Song

EXPECTED_METADATA = {
    "TIT2": ["Fixture title"],
    "TPE1": ["Fixture artist"],
    "TALB": ["Fixture album"],
}


def song(song_id: str) -> Song:
    return Song(song_id, f"https://example.test/{song_id}", song_id, "Artist")


def states(snapshot) -> list[str]:
    return [item.state.value for item in snapshot.items]


class FakeDownloader:
    def __init__(self) -> None:
        self.failed = set()
        self.calls = []
        self.active = self.maximum_active = 0
        self._lock = Lock()

    def fail_on(self, song_id: str) -> None:
        self.failed.add(song_id)

    def download(self, item, _profile, root, on_progress, _cancel) -> Path:
        self._enter(item.id)
        try:
            on_progress(ProgressEvent(item.id, "downloading", 50.0))
            return self._finish(item, root)
        finally:
            self._leave()

    def _enter(self, song_id: str) -> None:
        with self._lock:
            self.calls.append(song_id)
            self.active += 1
            self.maximum_active = max(self.maximum_active, self.active)

    def _finish(self, item, root) -> Path:
        if item.id in self.failed:
            raise RuntimeError(f"failed: {item.id}")
        path = root / f"{item.id}.mp3"
        path.write_bytes(b"mp3")
        return path

    def _leave(self) -> None:
        with self._lock:
            self.active -= 1


class BlockingDownloader(FakeDownloader):
    def __init__(self, blocked: str) -> None:
        super().__init__()
        self.blocked = blocked
        self.started = Event()
        self.cancel = Event()

    def download(self, item, profile, root, on_progress, cancel) -> Path:
        self.cancel = cancel
        return super().download(item, profile, root, on_progress, cancel)

    def _finish(self, item, root) -> Path:
        if item.id != self.blocked:
            return super()._finish(item, root)
        self.started.set()
        return self._await_cancel(item, root)

    def _await_cancel(self, item, root) -> Path:
        if not self.cancel.wait(1):
            raise TimeoutError("cancel was not signaled")
        raise DownloadCanceled("cancelado pelo usuário")


class CancelAfterPublishManager(JobManager):
    def _success(self, job, item, path) -> None:
        self.cancel(job.id)
        super()._success(job, item, path)


class ReceiptFailingHistory:
    def record(self, _song_id) -> None:
        raise OSError("receipt unavailable")


class TaggedDownloader(FakeDownloader):
    def __init__(self, writer, song_id="published"):
        super().__init__()
        self.writer, self.song_id = writer, song_id

    def _finish(self, item, root) -> Path:
        path = root / f"{item.id}.mp3"
        return self.writer(path, self.song_id)


class MissingPathDownloader(FakeDownloader):
    def _finish(self, item, root) -> Path:
        return root / f"missing-{item.id}.mp3"


@pytest.fixture
def context(tmp_path):
    profile = ChromeProfile("Default", "Pessoal", tmp_path)
    return DownloadContext(profile, tmp_path, History(tmp_path))


@pytest.mark.asyncio
async def test_failure_does_not_stop_next_song_in_serial_order(context):
    downloader, manager = failing_manager("a")
    job_id = await manager.start([song("a"), song("b")], context)
    snapshot = await manager.wait(job_id)
    result = states(snapshot), downloader.calls, downloader.maximum_active
    assert result == (["failed", "completed"], ["a", "b"], 1)
    assert context.history.completed() == {"b"}


@pytest.mark.asyncio
async def test_concurrent_starts_allow_only_one_nonterminal_job(context):
    downloader = BlockingDownloader("same")
    manager = JobManager(downloader)
    results = await concurrent_starts(manager, context)
    assert len([result for result in results if isinstance(result, str)]) == 1
    assert len([result for result in results if isinstance(result, ValueError)]) == 1
    await _stop(manager, next(result for result in results if isinstance(result, str)))


@pytest.mark.asyncio
async def test_new_job_is_allowed_after_previous_job_is_terminal(context):
    manager = JobManager(FakeDownloader())
    await manager.wait(await manager.start([song("first")], context))
    second = await manager.start([song("second")], context)
    assert states(await manager.wait(second)) == ["completed"]


@pytest.mark.asyncio
async def test_cancel_stops_active_and_never_starts_queued(context):
    downloader, manager = blocking_manager("a")
    job_id = await manager.start([song("a"), song("b")], context)
    assert await _wait_thread_event(downloader.started)
    manager.cancel(job_id)
    snapshot = await manager.wait(job_id)
    assert (states(snapshot), downloader.calls) == (["canceled", "canceled"], ["a"])


@pytest.mark.asyncio
async def test_cancel_preserves_completed_item_and_history(context):
    downloader, manager = blocking_manager("b")
    job_id = await manager.start([song("a"), song("b"), song("c")], context)
    assert await _wait_thread_event(downloader.started)
    manager.cancel(job_id)
    snapshot = await manager.wait(job_id)
    assert state_history(snapshot, context) == (["completed", "canceled", "canceled"], {"a"})


@pytest.mark.asyncio
async def test_cancel_after_published_path_keeps_completion(context):
    manager = CancelAfterPublishManager(FakeDownloader())
    snapshot = await manager.wait(await manager.start([song("published")], context))
    assert state_history(snapshot, context) == (["completed"], {"published"})


@pytest.mark.asyncio
async def test_cancel_after_path_does_not_hide_receipt_failure(context):
    context = DownloadContext(context.profile, context.root, ReceiptFailingHistory())
    manager = CancelAfterPublishManager(FakeDownloader())
    snapshot = await manager.wait(await manager.start([song("published")], context))
    assert states(snapshot) == ["failed"]


@pytest.mark.asyncio
async def test_tagged_path_recovers_receipt_failure_without_retry(context, mp3_factory):
    failed = DownloadContext(context.profile, context.root, ReceiptFailingHistory())
    manager = JobManager(TaggedDownloader(mp3_factory))
    snapshot = await manager.wait(await manager.start([song("published")], failed))
    _assert_recovered(snapshot, context)
    await _assert_no_failed_retry(manager, snapshot.id)


@pytest.mark.asyncio
async def test_old_matching_mp3_cannot_recover_new_raw_path(context, mp3_factory):
    mp3_factory(context.root / "old.mp3", "published")
    failed = DownloadContext(context.profile, context.root, ReceiptFailingHistory())
    manager = JobManager(FakeDownloader())
    snapshot = await manager.wait(await manager.start([song("published")], failed))
    assert states(snapshot) == ["failed"]


@pytest.mark.asyncio
async def test_id3_only_returned_path_cannot_recover_receipt_failure(context):
    failed = DownloadContext(context.profile, context.root, ReceiptFailingHistory())
    manager = JobManager(TaggedDownloader(_write_id3_only))
    snapshot = await manager.wait(await manager.start([song("published")], failed))
    assert states(snapshot) == ["failed"]


@pytest.mark.asyncio
async def test_wrong_id_returned_path_cannot_recover_receipt_failure(context, mp3_factory):
    failed = DownloadContext(context.profile, context.root, ReceiptFailingHistory())
    manager = JobManager(TaggedDownloader(mp3_factory, "other"))
    snapshot = await manager.wait(await manager.start([song("published")], failed))
    assert states(snapshot) == ["failed"]


@pytest.mark.asyncio
async def test_missing_returned_path_cannot_use_other_matching_mp3(context, mp3_factory):
    mp3_factory(context.root / "old.mp3", "published")
    failed = DownloadContext(context.profile, context.root, ReceiptFailingHistory())
    manager = JobManager(MissingPathDownloader())
    snapshot = await manager.wait(await manager.start([song("published")], failed))
    assert states(snapshot) == ["failed"]


@pytest.mark.asyncio
async def test_history_replace_failure_still_completes_without_retry(context, monkeypatch):
    _fail_history_replace(monkeypatch)
    manager = JobManager(FakeDownloader())
    snapshot = await manager.wait(await manager.start([song("published")], context))
    assert states(snapshot) == ["completed"]
    with pytest.raises(ValueError, match="não possui falhas"):
        await manager.retry_failed(snapshot.id)


@pytest.mark.asyncio
async def test_unsafe_receipt_entry_fails_job_without_new_history(context):
    context.history.record("kept")
    link = _receipt_symlink(context.root)
    manager = JobManager(FakeDownloader())
    snapshot = await manager.wait(await manager.start([song("new")], context))
    assert states(snapshot) == ["failed"]
    _assert_history_after_unlink(context.history, link)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (SessionExpired("safe"), "session_expired"),
        (ProviderAuthChanged("safe"), "provider_auth_changed"),
        (NetworkUnavailable("safe"), "network_unavailable"),
        (OSError(errno.ENOSPC, "secret"), "disk_full"),
        (
            DownloadError("outer secret", (OSError, OSError(errno.ENOSPC, "secret"), None)),
            "disk_full",
        ),
    ],
)
def test_job_error_categories_are_stable_and_redacted(error, code):
    from localdeck.jobs import classify_job_error

    assert classify_job_error(error)["code"] == code
    assert "secret" not in classify_job_error(error)["message"]


@pytest.mark.asyncio
async def test_retry_contains_only_failed_items_from_terminal_job(context):
    _downloader, manager = failing_manager("failed-id")
    first = await manager.wait(await manager.start([song("failed-id"), song("ok-id")], context))
    retry = await manager.retry_failed(first.id)
    assert [item.song.id for item in manager.snapshot(retry).items] == ["failed-id"]
    await manager.wait(retry)


@pytest.mark.asyncio
async def test_retry_rejects_job_that_is_still_running(context):
    downloader, manager = blocking_manager("active")
    job_id = await manager.start([song("active")], context)
    assert await _wait_thread_event(downloader.started)
    await assert_retry_rejected(manager, job_id)
    manager.cancel(job_id)
    await manager.wait(job_id)


@pytest.mark.asyncio
async def test_progress_updates_active_item_snapshot(context):
    downloader, manager = blocking_manager("active")
    job_id = await manager.start([song("active")], context)
    assert await _wait_thread_event(downloader.started)
    item = manager.snapshot(job_id).items[0]
    assert (item.state.value, item.progress.percent) == ("active", 50.0)
    await _stop(manager, job_id)


@pytest.mark.asyncio
async def test_events_starts_with_encoded_snapshot(context):
    manager = JobManager(FakeDownloader())
    snapshot = await manager.wait(await manager.start([song("done")], context))
    stream, payload = await first_event(manager, snapshot.id)
    assert (payload["id"], payload["terminal"]) == (snapshot.id, True)
    assert payload["items"][0]["state"] == "completed"
    await stream.aclose()


@pytest.mark.asyncio
async def test_events_emits_heartbeat_and_removes_subscriber(context):
    downloader, manager = blocking_manager("active", heartbeat_seconds=0.01)
    job_id = await started_job(manager, downloader, context)
    stream, event = await next_event(manager, job_id)
    assert event == ": heartbeat\n\n"
    await _stop(manager, job_id, stream)
    assert manager._jobs[job_id].subscribers == set()


@pytest.mark.asyncio
async def test_events_delivers_terminal_snapshot_before_closing(context):
    downloader, manager = blocking_manager("active")
    job_id = await started_job(manager, downloader, context)
    stream, _payload = await first_event(manager, job_id)
    await cancel_and_wait(manager, job_id)
    events = [event async for event in stream if event.startswith("data: ")]
    assert events and sse_data(events[-1])["terminal"] is True


async def _wait_thread_event(event: Event) -> bool:
    return await asyncio.to_thread(event.wait, 1)


async def _stop(manager, job_id, stream=None) -> None:
    manager.cancel(job_id)
    await manager.wait(job_id)
    if stream is not None:
        await stream.aclose()


async def cancel_and_wait(manager, job_id) -> None:
    manager.cancel(job_id)
    await manager.wait(job_id)


def sse_data(event: str) -> dict:
    return json.loads(event.removeprefix("data: ").strip())


def failing_manager(song_id: str):
    downloader = FakeDownloader()
    downloader.fail_on(song_id)
    return downloader, JobManager(downloader)


def blocking_manager(song_id: str, heartbeat_seconds: float = 15.0):
    downloader = BlockingDownloader(song_id)
    return downloader, JobManager(downloader, heartbeat_seconds)


def state_history(snapshot, context) -> tuple[list[str], set[str]]:
    return states(snapshot), context.history.completed()


async def assert_retry_rejected(manager, job_id) -> None:
    with pytest.raises(ValueError, match="terminado"):
        await manager.retry_failed(job_id)


async def _assert_no_failed_retry(manager, job_id) -> None:
    with pytest.raises(ValueError, match="não possui falhas"):
        await manager.retry_failed(job_id)


async def started_job(manager, downloader, context) -> str:
    job_id = await manager.start([song("active")], context)
    assert await _wait_thread_event(downloader.started)
    return job_id


async def next_event(manager, job_id):
    stream = manager.events(job_id)
    await anext(stream)
    return stream, await anext(stream)


async def first_event(manager, job_id):
    stream = manager.events(job_id)
    return stream, sse_data(await anext(stream))


async def concurrent_starts(manager, context):
    return await asyncio.gather(
        manager.start([song("same")], context),
        manager.start([song("same")], context),
        return_exceptions=True,
    )


def _fail_history_replace(monkeypatch):
    replace = os.replace
    monkeypatch.setattr("localdeck.history.os.replace", _history_replace_failure(replace))


def _history_replace_failure(replace):
    def fail(source, target):
        if Path(target).name == "history.json":
            raise OSError("aggregate replace failed")
        return replace(source, target)

    return fail


def _receipt_symlink(root):
    outside = root / "outside.json"
    outside.write_text('{"version": 1, "song_id": "outside"}')
    link = root / ".localdeck" / "history-receipts" / "unsafe.json"
    link.symlink_to(outside)
    return link


def _assert_history_after_unlink(history, link):
    link.unlink()
    assert history.completed() == {"kept"}


def _write_id3_only(path, song_id):
    tags = ID3()
    tags.add(TXXX(encoding=3, desc="LOCALDECK_ID", text=[song_id]))
    tags.save(path)
    return path


def _assert_preserved_mp3(path):
    audio, tags = MP3(path), ID3(path)
    assert round(audio.info.bitrate / 1000) == 320
    assert _text_metadata(tags) == EXPECTED_METADATA
    assert any(isinstance(frame, APIC) for frame in tags.values())
    assert tags.getall("TXXX:LOCALDECK_ID")[0].text == ["published"]


def _text_metadata(tags):
    return {key: tags[key].text for key in EXPECTED_METADATA}


def _assert_recovered(snapshot, context):
    assert states(snapshot) == ["completed"]
    assert History(context.root).completed() == {"published"}
    _assert_preserved_mp3(context.root / "published.mp3")
