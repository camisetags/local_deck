import json
from pathlib import Path

import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).parents[2]
SCREENSHOTS = ROOT / "tests/e2e/screenshots"
ERROR_COPY = [
    ("session_expired", "Sua sessão expirou. Entre novamente no YouTube Music pelo Chrome."),
    ("provider_auth_changed", "O acesso mudou. Atualize o LocalDeck e tente novamente."),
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


def start_after_dark(page, url):
    load_library(page, url)
    page.get_by_role("checkbox", name="Selecionar After Dark").check()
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


def watch_cancels(page):
    requests = []
    page.on(
        "request",
        lambda request: requests.append(request.url) if "/cancel" in request.url else None,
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


@pytest.mark.parametrize("code,expected", ERROR_COPY)
def test_error_codes_render_stable_actionable_copy(page, localdeck_server, code, expected):
    page.route("**/api/library/load", error_route(code))
    load_library(page, localdeck_server)
    expect(page.get_by_role("alert")).to_have_text(expected)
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
