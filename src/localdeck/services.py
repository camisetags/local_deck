import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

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
        songs = self.library.fetch(profile)
        self.state = RuntimeState(profile, songs)
        return songs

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
