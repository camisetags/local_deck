import shutil
from _thread import LockType
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

from localdeck.chrome import list_profiles
from localdeck.destination import DestinationRegistry
from localdeck.history import History
from localdeck.jobs import DownloadContext, JobManager
from localdeck.library import MusicLibrary, YtDlpLibrary
from localdeck.models import ChromeProfile, PrerequisiteStatus, Song
from localdeck.prerequisites import check_prerequisites

CHROME_ROOT = Path.home() / "Library/Application Support/Google/Chrome"
ProfileSource = Callable[[], tuple[ChromeProfile, ...]]
PrerequisiteChecker = Callable[[], PrerequisiteStatus]


class LibraryNotLoaded(RuntimeError):
    pass


class ProfileNotFound(LookupError):
    pass


@dataclass(slots=True)
class RuntimeState:
    profile: ChromeProfile | None = None
    songs: list[Song] = field(default_factory=list)


@dataclass(slots=True)
class Services:
    profiles: ProfileSource
    library: MusicLibrary
    destinations: DestinationRegistry
    jobs: JobManager
    prerequisites: PrerequisiteChecker
    state: RuntimeState = field(default_factory=RuntimeState)
    _load_lock: LockType = field(default_factory=Lock, init=False, repr=False)
    _load_generation: int = field(default=0, init=False, repr=False)

    @property
    def songs(self) -> list[Song]:
        if self.state.profile is None:
            raise LibraryNotLoaded("Biblioteca ainda não carregada")
        return self.state.songs

    def profile(self, key: str) -> ChromeProfile:
        profile = next((item for item in self.profiles() if item.key == key), None)
        if profile is None:
            raise ProfileNotFound("Perfil não encontrado")
        return profile

    def load(self, profile: ChromeProfile) -> list[Song]:
        generation = self._next_load_generation()
        songs = self.library.fetch(profile)
        self._commit_load(generation, profile, songs)
        return songs

    def _next_load_generation(self) -> int:
        with self._load_lock:
            self._load_generation += 1
            return self._load_generation

    def _commit_load(self, generation: int, profile: ChromeProfile, songs: list[Song]) -> None:
        with self._load_lock:
            if generation == self._load_generation:
                self.state = RuntimeState(profile, songs)

    def context(self, root: Path) -> DownloadContext:
        if self.state.profile is None:
            raise LibraryNotLoaded("Biblioteca ainda não carregada")
        return DownloadContext(self.state.profile, root, History(root))


def chrome_profiles() -> tuple[ChromeProfile, ...]:
    return list_profiles(CHROME_ROOT)


def prerequisite_status() -> PrerequisiteStatus:
    return check_prerequisites(shutil.which)


def default_services() -> Services:
    return Services(
        chrome_profiles, YtDlpLibrary(), DestinationRegistry(), JobManager(), prerequisite_status
    )
