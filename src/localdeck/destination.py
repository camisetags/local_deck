import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


class InvalidDestination(ValueError):
    """Raised when the selected destination cannot be used safely."""


class UnknownDestination(KeyError):
    """Raised when a destination ID was not authorized in this registry."""


@dataclass(frozen=True, slots=True)
class DestinationView:
    id: str
    name: str


def macos_picker() -> Path | None:
    script = 'POSIX path of (choose folder with prompt "Escolha a pasta dos MP3s")'
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return Path(result.stdout.strip()) if result.returncode == 0 else None


class DestinationRegistry:
    def __init__(self, picker: Callable[[], Path | None] = macos_picker):
        self._picker = picker
        self._paths: dict[str, Path] = {}

    def choose(self) -> DestinationView | None:
        path = self._picker()
        if path is None:
            return None
        return self._authorize(path)

    def resolve(self, destination_id: str) -> Path:
        try:
            return self._paths[destination_id]
        except KeyError:
            raise UnknownDestination("Destino não autorizado") from None

    def _authorize(self, path: Path) -> DestinationView:
        resolved = path.resolve()
        if not resolved.is_dir() or not os.access(resolved, os.W_OK):
            raise InvalidDestination("A pasta escolhida não é gravável")
        destination_id = uuid4().hex
        self._paths[destination_id] = resolved
        return DestinationView(destination_id, resolved.name)
