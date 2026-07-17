import json
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).parents[2]
SCREENSHOTS = ROOT / "tests/e2e/screenshots"
ERROR_COPY = [
    (
        "session_expired",
        "Sua sessão expirou. Escolha outro perfil ou entre novamente no YouTube Music pelo Chrome.",
    ),
    (
        "provider_auth_changed",
        "O acesso mudou. Escolha outro perfil ou entre novamente no YouTube Music pelo Chrome.",
    ),
    ("network_unavailable", "Sem conexão. Verifique sua rede e tente novamente."),
    ("disk_full", "A pasta escolhida está sem espaço. Libere espaço na pasta escolhida."),
    ("destination_not_authorized", "Escolha novamente a pasta de destino."),
    ("track_unavailable", "Esta faixa não está disponível para download."),
]


def screenshot(page, name):
    SCREENSHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SCREENSHOTS / name, full_page=True)


def load_library(page, url):
    page.goto(url)
    page.get_by_role("button", name="Carregar minhas curtidas").click()


def prepare_after_dark(page, url):
    load_library(page, url)
    page.get_by_role("checkbox", name="Selecionar After Dark").check()


def start_after_dark(page, url):
    prepare_after_dark(page, url)
    page.get_by_role("button", name="Baixar 1 selecionada").click()


def error_route(code):
    def handler(route):
        payload = {"error": {"code": code, "message": "/Users/private/token=secret"}}
        route.fulfill(status=503, json=payload)

    return handler


def failed_payload(code="track_unavailable"):
    song = {"id": "after-dark", "title": "After Dark", "artist": "Mr.Kitty"}
    item = {"song": song, "state": "failed", "error": {"code": code, "message": "secret"}}
    return {"id": "job-1", "items": [item], "terminal": True}


def failed_event(route):
    body = f"data: {json.dumps(failed_payload())}\n\n"
    route.fulfill(body=body, content_type="text/event-stream")


def terminal_payload(states):
    song = {"id": "after-dark", "title": "After Dark", "artist": "Mr.Kitty"}
    items = [{"song": song, "state": state} for state in states]
    return {"id": "job-1", "items": items, "terminal": True}


def terminal_event(states):
    def handler(route):
        body = f"data: {json.dumps(terminal_payload(states))}\n\n"
        route.fulfill(body=body, content_type="text/event-stream")

    return handler


class FailedThenEmpty:
    def __init__(self):
        self.calls = 0

    def __call__(self, route):
        self.calls += 1
        body = f"data: {json.dumps(failed_payload())}\n\n" if self.calls == 1 else ""
        route.fulfill(body=body, content_type="text/event-stream")


class FailedThenServer:
    def __init__(self):
        self.calls = 0

    def __call__(self, route):
        self.calls += 1
        if self.calls > 1:
            return route.fallback()
        failed_event(route)


class PreviewAfterTerminal:
    def __init__(self):
        self.calls = 0

    def __call__(self, route):
        self.calls += 1
        ids = ["after-dark", "midnight-city"] if self.calls == 1 else ["midnight-city"]
        route.fulfill(json={"count": len(ids), "ids": ids})


class ReconnectThenTerminal:
    def __init__(self):
        self.calls = 0

    def __call__(self, route):
        self.calls += 1
        if self.calls == 2:
            page_wait(0.3)
        route.fulfill(body=recovery_event(self.calls == 2), content_type="text/event-stream")


def page_wait(seconds):
    time.sleep(seconds)


def recovery_event(terminal):
    song = {"id": "after-dark", "title": "After Dark", "artist": "Mr.Kitty"}
    item = {"song": song, "state": "completed" if terminal else "active"}
    snapshot = {"id": "job-1", "items": [item], "terminal": terminal}
    return f"retry: 25\ndata: {json.dumps(snapshot)}\n\n"


class EmptyIncremental:
    def __init__(self):
        self.synced = False
        self.preview_calls = 0

    def preview(self, route):
        self.preview_calls += 1
        ids = [] if self.synced else ["after-dark"]
        route.fulfill(json={"count": len(ids), "ids": ids})

    def start(self, route):
        self.synced = True
        route.fulfill(json={"job_id": None})


def watch_cancels(page):
    requests = []
    page.on(
        "request",
        lambda request: requests.append(request.url) if "/cancel" in request.url else None,
    )
    return requests


def watch_requests(page, marker):
    requests = []
    page.on(
        "request", lambda request: requests.append(request.url) if marker in request.url else None
    )
    return requests


def request_cancel(page):
    page.get_by_role("button", name="Cancelar").click()
    page.wait_for_timeout(100)


def pending_jobs(services, terminal=False, error=False):
    jobs = services.jobs
    jobs.block_cancel, jobs.terminal_on_cancel = True, terminal
    jobs.cancel_error = error
    return jobs


def activate_cancel_twice(page):
    button = page.get_by_role("button", name="Cancelar")
    button.dispatch_event("click")
    button.dispatch_event("click")
    page.wait_for_timeout(50)


def release_cancel(page, jobs):
    jobs.release_cancel.set()
    page.wait_for_timeout(100)


def assert_cancel_state(page, requests):
    expect(page.get_by_role("heading", name="Cancelamento solicitado")).to_be_visible()
    button = page.get_by_role("button", name="Cancelar")
    expect(button).to_be_disabled()
    button.dispatch_event("click")
    page.wait_for_timeout(50)
    assert len(requests) == 1


def assert_start_actions_disabled(page):
    expect(page.get_by_role("button", name="Baixar 1 selecionada")).to_be_disabled()
    expect(page.get_by_role("button", name="Sincronizar novas")).to_be_disabled()


def assert_recovery_complete(page):
    expect(page.get_by_role("heading", name="Transferência encerrada")).to_be_visible()
    expect(page.get_by_role("button", name="Baixar 1 selecionada")).to_be_enabled()
    expect(page.locator("#stream-status")).to_be_hidden()
    expect(page.locator("tr[data-song-id='after-dark']")).to_contain_text("Baixada")


def assert_recovery_state(page):
    assert_start_actions_disabled(page)
    assert_recovery_complete(page)


def activate_download_twice(page, jobs):
    button = page.get_by_role("button", name="Baixar 1 selecionada")
    button.dispatch_event("click")
    assert jobs.start_started.wait(1)
    button.dispatch_event("click")
    page.wait_for_timeout(100)


def release_start(page, jobs):
    jobs.release_start.set()
    page.wait_for_timeout(100)


def route_empty_incremental(page, flow):
    page.route("**/api/jobs/incremental/preview", flow.preview)
    page.route("**/api/jobs/incremental", flow.start)


def route_recovery(page):
    flow, preview = ReconnectThenTerminal(), PreviewAfterTerminal()
    page.route("**/api/jobs/*/events", flow)
    page.route("**/api/jobs/incremental/preview", preview)
    return flow, preview


def confirm_sync(page, url):
    load_library(page, url)
    page.get_by_role("button", name="Sincronizar novas").click()
    page.get_by_role("button", name="Confirmar 1 download").click()


def start_downloaded_intro(page, url):
    load_library(page, url)
    page.get_by_role("button", name="Escolher pasta").click()
    page.get_by_role("checkbox", name="Selecionar Intro").check()
    page.get_by_role("button", name="Baixar 1 selecionada").click()


def assert_empty_manual(page):
    expect(page.locator("#summary-title")).to_have_text("As faixas selecionadas já estão baixadas")
    expect(page.locator("tr[data-song-id='intro']")).to_contain_text("Baixada")


def start_pending_retry(page, jobs):
    button = page.get_by_role("button", name="Repetir 1 falha")
    button.dispatch_event("click")
    assert jobs.retry_started.wait(1)
    expect(button).to_be_disabled()


def assert_retry_admission(page, jobs):
    page.get_by_role("button", name="Repetir 1 falha").dispatch_event("click")
    page.get_by_role("button", name="Baixar 1 selecionada").dispatch_event("click")
    page.get_by_role("button", name="Sincronizar novas").dispatch_event("click")
    page.wait_for_timeout(100)
    assert (jobs.retry_calls, jobs.start_calls) == (1, 1)
    expect(page.get_by_role("alert")).to_be_hidden()


def prepare_pending_retry(page, url, jobs):
    jobs.block_retry = True
    page.route("**/api/jobs/*/events", FailedThenServer())
    start_after_dark(page, url)
    start_pending_retry(page, jobs)


@pytest.mark.parametrize("code,expected", ERROR_COPY)
def test_error_codes_render_stable_actionable_copy(page, localdeck_server, code, expected):
    page.route("**/api/library/load", error_route(code))
    load_library(page, localdeck_server)
    expect(page.get_by_role("alert")).to_have_text(expected)
    if code in {"session_expired", "provider_auth_changed"}:
        expect(page.get_by_label("Perfil do Chrome")).to_be_visible()
    assert "secret" not in page.get_by_role("alert").inner_text()


def test_error_state_has_visual_evidence(page, localdeck_server):
    page.route("**/api/library/load", error_route("track_unavailable"))
    load_library(page, localdeck_server)
    screenshot(page, "task9-error.png")
    expect(page.get_by_role("alert")).to_contain_text("não está disponível")


def test_failed_track_explains_unavailability_without_leak(page, localdeck_server):
    page.route("**/api/jobs/*/events", failed_event)
    start_after_dark(page, localdeck_server)
    expect(page.get_by_text("Esta faixa não está disponível para download.")).to_be_visible()
    assert "secret" not in page.locator("#queue").inner_text()


def test_failed_track_can_be_retried(page, localdeck_server):
    page.route("**/api/jobs/*/events", FailedThenEmpty())
    start_after_dark(page, localdeck_server)
    expect(page.get_by_role("button", name="Repetir 1 falha")).to_be_visible()
    screenshot(page, "task9-summary.png")
    page.get_by_role("button", name="Repetir 1 falha").click()
    expect(page.get_by_text("1 música na fila")).to_be_visible()


def test_pending_retry_admits_no_other_start(page, localdeck_server, fake_services):
    jobs = fake_services.jobs
    prepare_pending_retry(page, localdeck_server, jobs)
    assert_retry_admission(page, jobs)
    jobs.release_retry.set()
    expect(page.get_by_role("heading", name="Transferência em andamento")).to_be_visible()


def test_failed_retry_releases_start_gate(page, localdeck_server, fake_services):
    fake_services.jobs.retry_error = True
    prepare_pending_retry(page, localdeck_server, fake_services.jobs)
    fake_services.jobs.release_retry.set()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.get_by_role("button", name="Repetir 1 falha")).to_be_enabled()
    expect(page.get_by_role("button", name="Baixar 1 selecionada")).to_be_enabled()


def test_active_job_disables_and_guards_start_actions(page, localdeck_server, fake_services):
    start_after_dark(page, localdeck_server)
    assert_start_actions_disabled(page)
    page.get_by_role("button", name="Baixar 1 selecionada").dispatch_event("click")
    page.get_by_role("button", name="Sincronizar novas").dispatch_event("click")
    assert fake_services.jobs.start_calls == 1


def test_pending_manual_start_rejects_second_activation(page, localdeck_server, fake_services):
    jobs = fake_services.jobs
    jobs.block_start = True
    prepare_after_dark(page, localdeck_server)
    activate_download_twice(page, jobs)
    assert jobs.start_calls == 1
    release_start(page, jobs)


def test_terminal_job_refreshes_preview_and_downloaded_badge(page, localdeck_server):
    preview = PreviewAfterTerminal()
    page.route("**/api/jobs/incremental/preview", preview)
    page.route("**/api/jobs/*/events", terminal_event(["completed"]))
    start_after_dark(page, localdeck_server)
    expect(page.locator("tr[data-song-id='after-dark']")).to_contain_text("Baixada")
    assert preview.calls == 2


def test_transient_stream_failure_reconnects_until_terminal(page, localdeck_server):
    flow, preview = route_recovery(page)
    starts = watch_requests(page, "/api/jobs/manual")
    start_after_dark(page, localdeck_server)
    expect(page.locator("#stream-status")).to_be_visible()
    assert_recovery_state(page)
    assert (flow.calls, preview.calls, len(starts)) == (2, 2, 1)


def test_null_incremental_job_refreshes_preview_without_opening_events(page, localdeck_server):
    flow = EmptyIncremental()
    events = watch_requests(page, "/events")
    route_empty_incremental(page, flow)
    confirm_sync(page, localdeck_server)
    expect(page.get_by_role("heading", name="Sua pasta já está sincronizada")).to_be_visible()
    assert (flow.preview_calls, events) == (2, [])


def test_null_manual_job_refreshes_without_opening_events(page, localdeck_server):
    previews = watch_requests(page, "/api/jobs/incremental/preview")
    events = watch_requests(page, "/events")
    start_downloaded_intro(page, localdeck_server)
    assert_empty_manual(page)
    assert (len(previews), events) == (2, [])


@pytest.mark.parametrize(
    "states,expected", [(["skipped"], "1 ignorada"), (["skipped"] * 2, "2 ignoradas")]
)
def test_terminal_summary_counts_skipped_tracks(page, localdeck_server, states, expected):
    page.route("**/api/jobs/*/events", terminal_event(states))
    start_after_dark(page, localdeck_server)
    expect(page.locator("#summary-copy")).to_contain_text(expected)


def test_two_cancel_activations_send_one_post(page, localdeck_server, fake_services):
    jobs = pending_jobs(fake_services)
    start_after_dark(page, localdeck_server)
    activate_cancel_twice(page)
    assert jobs.cancel_calls == 1
    jobs.release_cancel.set()


def test_terminal_snapshot_survives_cancel_response(page, localdeck_server, fake_services):
    jobs = pending_jobs(fake_services, terminal=True)
    start_after_dark(page, localdeck_server)
    page.get_by_role("button", name="Cancelar").dispatch_event("click")
    expect(page.get_by_role("heading", name="Transferência encerrada")).to_be_visible()
    release_cancel(page, jobs)
    expect(page.get_by_role("heading", name="Transferência encerrada")).to_be_visible()


def test_cancel_error_rolls_back_current_nonterminal_job(page, localdeck_server, fake_services):
    jobs = pending_jobs(fake_services, error=True)
    start_after_dark(page, localdeck_server)
    page.get_by_role("button", name="Cancelar").dispatch_event("click")
    release_cancel(page, jobs)
    expect(page.get_by_role("heading", name="Transferência em andamento")).to_be_visible()
    expect(page.get_by_role("button", name="Cancelar")).to_be_enabled()


def test_cancel_request_survives_nonterminal_snapshot(page, localdeck_server):
    requests = watch_cancels(page)
    start_after_dark(page, localdeck_server)
    screenshot(page, "task9-active-queue.png")
    request_cancel(page)
    assert_cancel_state(page, requests)


def test_cancel_remains_keyboard_operable(page, localdeck_server):
    start_after_dark(page, localdeck_server)
    page.get_by_role("button", name="Cancelar").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Cancelamento solicitado")).to_be_visible()
