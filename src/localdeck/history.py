import json
import os
import tempfile
from pathlib import Path


class History:
    def __init__(self, root: Path):
        self._root = root.resolve()
        self._directory = self._root / ".localdeck"
        self._path = self._directory / "history.json"

    def completed(self) -> set[str]:
        if self._has_unsafe_link():
            return set()
        return _completed_ids(self._read_payload())

    def _has_unsafe_link(self) -> bool:
        return self._directory.is_symlink() or self._path.is_symlink()

    def _read_payload(self) -> object:
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}

    def record(self, song_id: str) -> None:
        values = self.completed() | {song_id}
        payload = json.dumps({"version": 1, "completed": sorted(values)})
        self._atomic_write(payload)

    def _atomic_write(self, payload: str) -> None:
        self._prepare_directory()
        temporary = self._write_temporary(payload)
        try:
            os.replace(temporary, self._path)
        finally:
            temporary.unlink(missing_ok=True)

    def _prepare_directory(self) -> None:
        if self._directory.is_symlink():
            raise OSError("Diretório de histórico inseguro")
        self._directory.mkdir(exist_ok=True)
        if not self._directory.resolve().is_relative_to(self._root):
            raise OSError("Diretório de histórico inseguro")

    def _write_temporary(self, payload: str) -> Path:
        with _temporary_file(self._directory) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            return Path(temporary.name)


def _completed_ids(payload: object) -> set[str]:
    if not isinstance(payload, dict) or payload.get("version") != 1:
        return set()
    values = payload.get("completed")
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        return set()
    return set(values)


def _temporary_file(directory: Path):
    return tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False)
