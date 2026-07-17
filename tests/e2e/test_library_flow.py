import json
import re
from pathlib import Path

import httpx
from playwright.sync_api import expect

from localdeck.chrome import ProfileDiscoveryError

ROOT = Path(__file__).parents[2]
VISUALS = ROOT / ".superpowers/sdd/screenshots"
CANONICAL_COLORS = {"#e9edf5", "#f9fbff", "#284ef5", "#ff693d", "#0b1535", "#a8ffdc"}
COLOR_FUNCTION = re.compile(r"\b(?:rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch)\(")
FAILED_SUMMARY = "0 concluídas · 1 falha · 0 canceladas · 0 ignoradas"
DEFERRED_REQUESTS = """
window.__localdeckDeferred = {library: [], preview: []};
const localdeckFetch = window.fetch.bind(window);
function deferredKind(url) {
  if (url.includes("/api/library/load")) return "library";
  if (url.includes("/api/jobs/incremental/preview")) return "preview";
  return null;
}
function queueDeferred(kind) {
  return new Promise((resolve) => window.__localdeckDeferred[kind].push(resolve));
}
window.fetch = (input, options) => {
  const url = typeof input === "string" ? input : input.url;
  const kind = deferredKind(url);
  if (kind) return queueDeferred(kind);
  return localdeckFetch(input, options);
};
window.__answerDeferred = async (kind, index, status, payload) => {
  const resolve = window.__localdeckDeferred[kind][index];
  const options = {status, headers: {"Content-Type": "application/json"}};
  resolve(new Response(JSON.stringify(payload), options));
  await new Promise(requestAnimationFrame);
  await new Promise(requestAnimationFrame);
};
"""


def load_library(page, localdeck_server):
    page.goto(localdeck_server)
    page.get_by_role("button", name="Carregar minhas curtidas").click()


def deferred_page(page, localdeck_server):
    page.add_init_script(DEFERRED_REQUESTS)
    page.goto(localdeck_server)


def wait_deferred(page, kind, count):
    script = "([kind, count]) => window.__localdeckDeferred[kind].length === count"
    page.wait_for_function(script, arg=[kind, count])


def answer_deferred(page, kind, index, status, payload):
    script = "args => window.__answerDeferred(...args)"
    page.evaluate(script, [kind, index, status, payload])


def library_payload(song_id, title):
    return {"songs": [{"id": song_id, "title": title, "artist": "LocalDeck"}]}


def auth_error_payload():
    return {"error": {"code": "session_expired", "message": "stale"}}


def preview_error_payload():
    return {"error": {"code": "network_unavailable", "message": "stale"}}


def expect_only_catalog(page, title, stale):
    expect(page.get_by_text(title, exact=True)).to_be_visible()
    expect(page.get_by_text(stale, exact=True)).to_be_hidden()
    expect(page.get_by_role("alert")).to_be_hidden()


def queue_two_default_loads(page):
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    page.locator("#load-library").dispatch_event("click")
    wait_deferred(page, "library", 2)


def queue_default_aba_loads(page):
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    page.get_by_label("Perfil do Chrome").select_option("Profile 2")
    page.get_by_label("Perfil do Chrome").select_option("Default")
    page.locator("#load-library").dispatch_event("click")
    wait_deferred(page, "library", 2)


def start_first_preview(page):
    page.get_by_role("button", name="Escolher pasta").click()
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    wait_deferred(page, "library", 1)
    answer_deferred(page, "library", 0, 200, library_payload("old", "Antiga"))
    wait_deferred(page, "preview", 1)


def start_latest_preview(page):
    page.locator("#load-library").dispatch_event("click")
    wait_deferred(page, "library", 2)
    answer_deferred(page, "library", 1, 200, library_payload("new", "Nova"))
    wait_deferred(page, "preview", 2)


def answer_preview_and_expect(page, index, ids, state):
    answer_deferred(page, "preview", index, 200, {"count": len(ids), "ids": ids})
    expect(page.get_by_role("row").filter(has_text="Nova")).to_contain_text(state)


def load_single_generation(page):
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    wait_deferred(page, "library", 1)
    answer_deferred(page, "library", 0, 200, library_payload("new", "Nova"))


def queue_same_generation_previews(page):
    page.get_by_role("button", name="Escolher pasta").click()
    wait_deferred(page, "preview", 1)
    page.get_by_role("button", name="Sincronizar novas").click()
    wait_deferred(page, "preview", 2)


def expect_latest_preview(page):
    expect(page.get_by_role("row").filter(has_text="Nova")).to_contain_text("Disponível")
    expect(page.get_by_role("alert")).to_be_hidden()


def watch_requests(page, marker):
    requests = []
    page.on(
        "request", lambda request: requests.append(request.url) if marker in request.url else None
    )
    return requests


def null_destination(route):
    route.fulfill(body="null", content_type="application/json")


def empty_library(route):
    route.fulfill(json={"songs": []})


def screenshot(page, name):
    VISUALS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=VISUALS / name, full_page=True)


def start_after_dark(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("checkbox", name="Selecionar After Dark").check()
    page.get_by_role("button", name="Baixar 1 selecionada").click()


def test_user_selects_and_starts_manual_download(page, localdeck_server):
    start_after_dark(page, localdeck_server)
    expect(page.get_by_text("After Dark — Mr.Kitty")).to_be_visible()


def choose_alternate_profile(page):
    profiles = page.get_by_label("Perfil do Chrome")
    expect(profiles).to_have_value("Default")
    profiles.select_option("Profile 2")
    page.get_by_role("button", name="Carregar minhas curtidas").click()


def test_user_can_choose_an_alternate_chrome_profile(page, localdeck_server, fake_services):
    page.goto(localdeck_server)
    choose_alternate_profile(page)
    expect(page.get_by_text("After Dark", exact=True)).to_be_visible()
    assert fake_services.library.loaded_profiles == ["Profile 2"]


def test_empty_library_marks_catalog_as_loaded(page, localdeck_server):
    page.route("**/api/library/load", empty_library)
    load_library(page, localdeck_server)
    expect(page.locator("#source-status")).to_have_text("Catálogo pronto")
    expect(page.locator("#catalog-count")).to_have_text("00 faixas")


def test_profile_change_clears_loaded_catalog_status(page, localdeck_server, fake_services):
    fake_services.library.delay = 0.2
    load_library(page, localdeck_server)
    page.get_by_label("Perfil do Chrome").select_option("Profile 2")
    page.wait_for_timeout(300)
    expect(page.locator("#source-status")).to_have_text("Aguardando")


def test_latest_same_profile_success_wins_in_browser(page, localdeck_server):
    deferred_page(page, localdeck_server)
    queue_two_default_loads(page)
    answer_deferred(page, "library", 1, 200, library_payload("new", "Nova"))
    expect(page.get_by_text("Nova", exact=True)).to_be_visible()
    answer_deferred(page, "library", 0, 200, library_payload("old", "Antiga"))
    expect_only_catalog(page, "Nova", "Antiga")


def test_stale_aba_auth_error_preserves_latest_catalog(page, localdeck_server):
    deferred_page(page, localdeck_server)
    queue_default_aba_loads(page)
    answer_deferred(page, "library", 1, 200, library_payload("new", "Nova"))
    expect(page.get_by_text("Nova", exact=True)).to_be_visible()
    answer_deferred(page, "library", 0, 401, auth_error_payload())
    expect_only_catalog(page, "Nova", "Antiga")


def test_stale_preview_does_not_replace_latest_badges(page, localdeck_server):
    deferred_page(page, localdeck_server)
    start_first_preview(page)
    start_latest_preview(page)
    answer_preview_and_expect(page, 1, ["new"], "Disponível")
    answer_preview_and_expect(page, 0, [], "Disponível")


def test_latest_preview_success_wins_within_same_library(page, localdeck_server):
    deferred_page(page, localdeck_server)
    load_single_generation(page)
    queue_same_generation_previews(page)
    answer_preview_and_expect(page, 1, ["new"], "Disponível")
    answer_preview_and_expect(page, 0, [], "Disponível")


def test_stale_preview_error_is_ignored_within_same_library(page, localdeck_server):
    deferred_page(page, localdeck_server)
    load_single_generation(page)
    queue_same_generation_previews(page)
    answer_preview_and_expect(page, 1, ["new"], "Disponível")
    answer_deferred(page, "preview", 0, 503, preview_error_payload())
    expect_latest_preview(page)


def test_backend_injects_single_real_token(page, localdeck_server):
    page.goto(localdeck_server)
    tokens = page.locator('meta[name="localdeck-token"]')
    assert tokens.count() == 1 and len(tokens.get_attribute("content")) >= 32
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    expect(page.get_by_text("After Dark", exact=True)).to_be_visible()


def test_e2e_fixture_uses_factory_and_finally():
    source = (ROOT / "tests/e2e/conftest.py").read_text()
    assert "from localdeck.app import create_app" in source
    assert "FastAPI()" not in source and "add_api_route" not in source
    assert "finally:" in source


def test_real_factory_rejects_untrusted_host(localdeck_server):
    response = httpx.get(f"{localdeck_server}/api/status", headers={"Host": "remote.test"})
    assert response.status_code == 400


def mutation_status(endpoint, headers):
    body = {"profile_key": "Default"}
    return httpx.post(endpoint, headers=headers, json=body).status_code


def test_mutations_require_origin_and_injected_token(page, localdeck_server):
    page.goto(localdeck_server)
    token = page.locator('meta[name="localdeck-token"]').get_attribute("content")
    endpoint = f"{localdeck_server}/api/library/load"
    origin_only = mutation_status(endpoint, {"Origin": localdeck_server})
    token_only = mutation_status(endpoint, {"X-LocalDeck-Token": token})
    assert (origin_only, token_only) == (403, 403)


def test_event_stream_get_needs_no_token(localdeck_server):
    response = httpx.get(f"{localdeck_server}/api/jobs/job-1/events")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")


def test_real_factory_mounts_static_assets(localdeck_server):
    response = httpx.get(f"{localdeck_server}/static/css/tokens.css")
    assert response.status_code == 200
    assert "--case-silver" in response.text


def test_user_searches_loaded_library(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("searchbox", name="Pesquisar biblioteca").fill("Midnight")
    expect(page.get_by_text("Midnight City", exact=True)).to_be_visible()
    expect(page.get_by_text("After Dark", exact=True)).to_be_hidden()


def test_incremental_requires_preview_confirmation(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("button", name="Sincronizar novas").click()
    expect(page.get_by_role("dialog").get_by_text("2 novas faixas")).to_be_visible()
    screenshot(page, "localdeck-dialog.png")
    page.get_by_role("button", name="Confirmar 2 downloads").click()
    expect(page.get_by_text("Transferência em andamento")).to_be_visible()


def blocked_status(route):
    route.fulfill(json={"python": True, "chrome": False, "ffmpeg": True, "node": True})


def test_missing_prerequisite_blocks_downloads(page, localdeck_server):
    page.route("**/api/status", blocked_status)
    page.goto(localdeck_server)
    expect(page.get_by_text("Abra o Chrome para acessar suas curtidas")).to_be_visible()
    expect(page.get_by_role("button", name="Carregar minhas curtidas")).to_be_disabled()
    expect(page.get_by_role("button", name="Escolher pasta")).to_be_disabled()
    expect(page.get_by_role("button", name="Sincronizar novas")).to_be_disabled()


def missing_node(route):
    route.fulfill(json={"python": True, "chrome": True, "ffmpeg": True, "node": False})


def test_missing_node_blocks_downloads(page, localdeck_server):
    page.route("**/api/status", missing_node)
    page.goto(localdeck_server)
    expect(page.get_by_text("Instale o Node.js 22 ou mais recente")).to_be_visible()
    expect(page.get_by_role("button", name="Escolher pasta")).to_be_disabled()


def test_progress_uses_nested_percent_and_portuguese(page, localdeck_server):
    start_after_dark(page, localdeck_server)
    expect(page.get_by_text("Baixando · 43%", exact=True)).to_be_visible()
    screenshot(page, "localdeck-progress.png")
    assert page.get_by_text("active", exact=True).is_hidden()


def library_error(route):
    payload = {"error": {"code": "provider_auth_changed", "message": "Atualize o LocalDeck."}}
    route.fulfill(status=502, json=payload)


def test_error_envelope_preserves_actionable_message(page, localdeck_server):
    page.route("**/api/library/load", library_error)
    page.goto(localdeck_server)
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    expect(page.get_by_role("alert")).to_contain_text("Escolha outro perfil ou entre novamente")
    expect(page.get_by_label("Perfil do Chrome")).to_be_visible()
    screenshot(page, "localdeck-error.png")


def test_auth_error_clears_loaded_catalog_status(page, localdeck_server):
    load_library(page, localdeck_server)
    page.route("**/api/library/load", library_error)
    page.locator("#load-library").dispatch_event("click")
    expect(page.locator("#source-status")).to_have_text("Aguardando")
    expect(page.get_by_role("alert")).to_be_visible()


def unavailable_profiles():
    raise ProfileDiscoveryError("private profile path")


def test_profile_bootstrap_failure_preserves_prerequisite_status(
    page, localdeck_server, fake_services
):
    fake_services.profiles = unavailable_profiles
    page.goto(localdeck_server)
    expect(page.locator("#system-state")).to_contain_text("Sistema pronto")
    expect(page.get_by_role("button", name="Carregar minhas curtidas")).to_be_disabled()


def test_destination_preview_derives_downloaded_badges(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("button", name="Escolher pasta").click()
    expect(page.get_by_role("row").filter(has_text="Intro")).to_contain_text("Baixada")
    page.get_by_label("Exibir").select_option("downloaded")
    expect(page.get_by_text("Intro", exact=True)).to_be_visible()
    assert page.get_by_text("After Dark", exact=True).is_hidden()


def test_destination_before_library_skips_preview(page, localdeck_server):
    previews = watch_requests(page, "/api/jobs/incremental/preview")
    page.goto(localdeck_server)
    page.get_by_role("button", name="Escolher pasta").click()
    expect(page.locator("#destination-name")).to_have_text("Músicas")
    expect(page.get_by_role("alert")).to_be_hidden()
    assert previews == []


def test_canceled_destination_aborts_manual_start(page, localdeck_server):
    starts = watch_requests(page, "/api/jobs/manual")
    page.route("**/api/destinations/choose", null_destination)
    start_after_dark(page, localdeck_server)
    page.wait_for_timeout(100)
    expect(page.get_by_role("alert")).to_be_hidden()
    assert starts == []


def failed_events(route):
    item = {
        "song": {"id": "after-dark", "title": "After Dark", "artist": "Mr.Kitty"},
        "state": "failed",
    }
    payload = {"id": "job-1", "items": [item], "terminal": True}
    route.fulfill(body=f"data: {json.dumps(payload)}\n\n", content_type="text/event-stream")


def completed_events(route):
    item = {
        "song": {"id": "after-dark", "title": "After Dark", "artist": "Mr.Kitty"},
        "state": "completed",
    }
    payload = {"id": "job-1", "items": [item], "terminal": True}
    route.fulfill(body=f"data: {json.dumps(payload)}\n\n", content_type="text/event-stream")


def test_failure_shows_retry_and_summary(page, localdeck_server):
    page.route("**/api/jobs/*/events", failed_events)
    start_after_dark(page, localdeck_server)
    expect(page.get_by_role("button", name="Repetir 1 falha")).to_be_visible()
    expect(page.locator("#summary-copy")).to_have_text(FAILED_SUMMARY)
    expect(page.get_by_text("Falhou", exact=True)).to_be_visible()
    screenshot(page, "localdeck-retry-summary.png")


def test_terminal_queue_heading_is_not_in_progress(page, localdeck_server):
    page.route("**/api/jobs/*/events", failed_events)
    start_after_dark(page, localdeck_server)
    expect(page.get_by_role("heading", name="Transferência encerrada")).to_be_visible()


def test_failed_terminal_hides_active_chrome(page, localdeck_server):
    page.route("**/api/jobs/*/events", failed_events)
    start_after_dark(page, localdeck_server)
    expect(page.get_by_role("heading", name="Transferência concluída com falhas")).to_be_visible()
    expect(page.get_by_text("Fila ativa", exact=True)).to_be_hidden()
    expect(page.get_by_role("button", name="Cancelar")).to_be_hidden()
    expect(page.locator(".transfer-ruler")).to_be_hidden()


def test_successful_terminal_uses_completed_summary(page, localdeck_server):
    page.route("**/api/jobs/*/events", completed_events)
    start_after_dark(page, localdeck_server)
    expect(page.get_by_role("heading", name="Transferência concluída", exact=True)).to_be_visible()


def empty_preview(route):
    route.fulfill(json={"count": 0, "ids": []})


def single_preview(route):
    route.fulfill(json={"count": 1, "ids": ["after-dark"]})


def test_incremental_preview_uses_singular_copy(page, localdeck_server):
    page.route("**/api/jobs/incremental/preview", single_preview)
    load_library(page, localdeck_server)
    page.get_by_role("button", name="Sincronizar novas").click()
    expect(page.get_by_text("1 nova faixa está pronta para baixar.")).to_be_visible()
    expect(page.get_by_role("button", name="Confirmar 1 download")).to_be_visible()


def test_incremental_zero_uses_summary_without_queue(page, localdeck_server):
    page.route("**/api/jobs/incremental/preview", empty_preview)
    load_library(page, localdeck_server)
    page.get_by_role("button", name="Sincronizar novas").click()
    expect(page.locator("#summary")).to_contain_text("Sua pasta já está sincronizada")
    assert page.get_by_role("dialog").is_hidden()
    assert page.locator("#queue").is_hidden()


def test_static_fonts_are_local_and_licensed():
    css = (ROOT / "src/localdeck/static/css/tokens.css").read_text()
    assert "fonts.googleapis" not in css and "fonts.gstatic" not in css
    assert len(list((ROOT / "src/localdeck/static/fonts").glob("OFL-*.txt"))) == 3


def interface_css():
    paths = (ROOT / "src/localdeck/static/css").glob("*.css")
    return "\n".join(path.read_text() for path in paths)


def test_css_uses_only_approved_palette_sources():
    css = interface_css()
    assert set(re.findall(r"#[0-9a-fA-F]{6}\b", css)) == CANONICAL_COLORS
    assert len(re.findall(r"#[0-9a-fA-F]{6}\b", css)) == len(CANONICAL_COLORS)
    assert COLOR_FUNCTION.search(css) is None


def test_catalog_layout_has_no_horizontal_overflow(page, localdeck_server):
    VISUALS.mkdir(parents=True, exist_ok=True)
    load_library(page, localdeck_server)
    page.screenshot(path=VISUALS / "localdeck-desktop.png", full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=VISUALS / "localdeck-mobile.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def button_colors(page):
    script = "node => [getComputedStyle(node).color, getComputedStyle(node).backgroundColor]"
    return page.locator("#sync-new").evaluate(script)


def css_channels(page, selector, prop):
    script = "(node, prop) => getComputedStyle(node)[prop]"
    value = page.locator(selector).evaluate(script, prop)
    return tuple(float(part) for part in re.findall(r"[\d.]+", value))


def composite(foreground, background):
    alpha = foreground[3] if len(foreground) == 4 else 1
    return tuple(foreground[i] * alpha + background[i] * (1 - alpha) for i in range(3))


def linear(channel):
    value = channel / 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    red, green, blue = (linear(channel) for channel in color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(page, selector):
    foreground = css_channels(page, selector, "color")
    background = css_channels(page, "body", "backgroundColor")
    light, dark = sorted((luminance(composite(foreground, background)), luminance(background)))
    return (dark + 0.05) / (light + 0.05)


def test_mobile_transfer_deck_is_compact_and_legible(page, localdeck_server):
    page.set_viewport_size({"width": 390, "height": 844})
    load_library(page, localdeck_server)
    deck_height = page.locator(".transfer-deck").bounding_box()["height"]
    colors = button_colors(page)
    assert deck_height < 500
    assert colors[0] != colors[1]


def test_header_copy_meets_wcag_contrast(page, localdeck_server):
    page.goto(localdeck_server)
    assert contrast_ratio(page, ".masthead__line") >= 4.5


def test_keyboard_focus_starts_at_catalog_skip_link(page, localdeck_server):
    page.goto(localdeck_server)
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Ir para o catálogo")
    expect(skip).to_be_focused()
    assert skip.evaluate("node => getComputedStyle(node).outlineStyle") != "none"
