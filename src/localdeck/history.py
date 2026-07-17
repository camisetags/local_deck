import json
import os
import tempfile
from hashlib import sha256
from pathlib import Path

from localdeck.identity import read_localdeck_id


class History:
    def __init__(self, root: Path):
        self._root = root.resolve()
        self._directory = self._root / ".localdeck"
        self._path = self._directory / "history.json"
        self._receipts = self._directory / "history-receipts"

    def completed(self) -> set[str]:
        tagged = self._tagged_ids()
        try:
            metadata = self._metadata_ids()
        except OSError:
            metadata = set()
        return tagged | metadata

    def _metadata_ids(self) -> set[str]:
        if self._has_unsafe_link():
            return set()
        return _completed_ids(self._read_payload(self._path)) | self._receipt_ids()

    def _tagged_ids(self) -> set[str]:
        try:
            paths = list(self._root.glob("*.mp3"))
        except OSError:
            return set()
        values = (_tagged_id(path) for path in paths)
        return {value for value in values if value is not None}

    def _has_unsafe_link(self) -> bool:
        paths = (self._directory, self._path, self._receipts)
        return any(path.is_symlink() for path in paths) or self._receipt_link_exists()

    def _receipt_link_exists(self) -> bool:
        if not self._receipts.is_dir():
            return False
        return any(path.is_symlink() for path in self._receipts.iterdir())

    def _read_payload(self, path: Path) -> object:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}

    def record(self, song_id: str) -> None:
        self._prepare_receipts()
        self._write_receipt(song_id)
        self._merge_receipts()

    def _write_receipt(self, song_id: str) -> None:
        payload = json.dumps({"version": 1, "song_id": song_id})
        _atomic_write(payload, self._receipt_path(song_id), self._receipts)

    def _receipt_path(self, song_id: str) -> Path:
        digest = sha256(song_id.encode("utf-8")).hexdigest()
        return self._receipts / f"{digest}.json"

    def _merge_receipts(self) -> None:
        self._validate_receipts()
        values = self.completed()
        if self._write_aggregate(values):
            self._clear_receipts(values)

    def _write_aggregate(self, values: set[str]) -> bool:
        payload = json.dumps({"version": 1, "completed": sorted(values)})
        try:
            _atomic_write(payload, self._path, self._directory)
        except OSError:
            return False
        return True

    def _clear_receipts(self, values: set[str]) -> None:
        for path in self._receipt_files():
            if _receipt_id(self._read_payload(path)) in values:
                _remove_receipt(path)

    def _receipt_ids(self) -> set[str]:
        values = (_receipt_id(self._read_payload(path)) for path in self._receipt_files())
        return {value for value in values if value is not None}

    def _receipt_files(self) -> list[Path]:
        if not self._receipts.is_dir():
            return []
        paths = self._receipts.glob("*.json")
        return [path for path in paths if path.is_file() and not path.is_symlink()]

    def _prepare_directory(self) -> None:
        if self._directory.is_symlink() or self._path.is_symlink():
            raise OSError("Diretório de histórico inseguro")
        self._directory.mkdir(exist_ok=True)
        if not self._directory.resolve().is_relative_to(self._root):
            raise OSError("Diretório de histórico inseguro")
        _sync_directory(self._root)

    def _prepare_receipts(self) -> None:
        self._prepare_directory()
        if self._receipts.is_symlink():
            raise OSError("Diretório de histórico inseguro")
        self._receipts.mkdir(exist_ok=True)
        self._validate_receipts()
        _sync_directory(self._directory)

    def _validate_receipts(self) -> None:
        outside = not self._receipts.resolve().is_relative_to(self._root)
        if outside or self._receipt_link_exists():
            raise OSError("Diretório de histórico inseguro")


def _completed_ids(payload: object) -> set[str]:
    if not isinstance(payload, dict) or payload.get("version") != 1:
        return set()
    values = payload.get("completed")
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        return set()
    return set(values)


def _tagged_id(path: Path) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    return read_localdeck_id(path)


def _receipt_id(payload: object) -> str | None:
    if not isinstance(payload, dict) or payload.get("version") != 1:
        return None
    value = payload.get("song_id")
    return value if isinstance(value, str) else None


def _remove_receipt(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _atomic_write(payload: str, target: Path, directory: Path) -> None:
    temporary = _write_temporary(payload, directory)
    try:
        os.replace(temporary, target)
        _sync_directory(directory)
    finally:
        temporary.unlink(missing_ok=True)


def _write_temporary(payload: str, directory: Path) -> Path:
    with _temporary_file(directory) as temporary:
        temporary.write(payload)
        temporary.flush()
        os.fsync(temporary.fileno())
        return Path(temporary.name)


def _sync_directory(directory: Path) -> None:
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _temporary_file(directory: Path):
    return tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False)
