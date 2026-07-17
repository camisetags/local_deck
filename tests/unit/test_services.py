from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock

from localdeck.models import ChromeProfile, PrerequisiteStatus, Song
from localdeck.services import Services

A = ChromeProfile("A", "Perfil A", Path("/profiles/A"))
B = ChromeProfile("B", "Perfil B", Path("/profiles/B"))
A1 = Song("a1", "https://example.test/a1", "A1", "Artist")
A2 = Song("a2", "https://example.test/a2", "A2", "Artist")
B1 = Song("b1", "https://example.test/b1", "B1", "Artist")


class OutOfOrderLibrary:
    def __init__(self, results):
        self.results, self.calls = results, 0
        self.started, self.release, self.lock = Event(), Event(), Lock()

    def _claim(self):
        with self.lock:
            call = self.calls
            self.calls += 1
            return call

    def fetch(self, _profile):
        call = self._claim()
        if call == 0:
            self.started.set()
            assert self.release.wait(1)
        return self.results[call]


def ready():
    return PrerequisiteStatus(True, True, True, True)


def service_set(library, profiles):
    return Services(lambda: profiles, library, object(), object(), ready)


def finish_stale(library, stale):
    library.release.set()
    stale.result(timeout=1)


def finish_out_of_order(services, library, first, second):
    with ThreadPoolExecutor(max_workers=2) as pool:
        stale = pool.submit(services.load, first)
        assert library.started.wait(1)
        latest = pool.submit(services.load, second)
        latest.result(timeout=1)
        finish_stale(library, stale)


def test_latest_profile_request_wins_when_old_fetch_finishes_last():
    library = OutOfOrderLibrary(([A1], [B1]))
    services = service_set(library, (A, B))
    finish_out_of_order(services, library, A, B)
    assert services.state.profile is B
    assert services.state.songs == [B1]


def test_latest_generation_wins_for_aba_requests():
    library = OutOfOrderLibrary(([A1], [A2]))
    services = service_set(library, (A,))
    finish_out_of_order(services, library, A, A)
    assert services.state.profile is A
    assert services.state.songs == [A2]
