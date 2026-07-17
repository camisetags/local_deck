from pathlib import Path

from playwright.sync_api import expect

ROOT = Path(__file__).parents[2]
VISUALS = ROOT / ".superpowers/sdd/screenshots"


def load_library(page, localdeck_server):
    page.goto(localdeck_server)
    page.get_by_role("button", name="Carregar minhas curtidas").click()


def test_user_selects_and_starts_manual_download(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("checkbox", name="Selecionar After Dark").check()
    page.get_by_role("button", name="Baixar 1 selecionada").click()
    expect(page.get_by_text("After Dark — Mr.Kitty")).to_be_visible()


def test_user_searches_loaded_library(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("searchbox", name="Pesquisar biblioteca").fill("Midnight")
    assert page.get_by_text("Midnight City", exact=True).is_visible()
    assert page.get_by_text("After Dark", exact=True).is_hidden()


def test_incremental_requires_preview_confirmation(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("button", name="Sincronizar novas").click()
    expect(page.get_by_role("dialog").get_by_text("2 novas faixas")).to_be_visible()
    page.get_by_role("button", name="Confirmar 2 downloads").click()
    expect(page.get_by_text("Transferência em andamento")).to_be_visible()


def empty_preview(route):
    route.fulfill(json={"count": 0, "ids": []})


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


def test_mobile_transfer_deck_is_compact_and_legible(page, localdeck_server):
    page.set_viewport_size({"width": 390, "height": 844})
    load_library(page, localdeck_server)
    deck_height = page.locator(".transfer-deck").bounding_box()["height"]
    colors = button_colors(page)
    assert deck_height < 500
    assert colors[0] != colors[1]


def test_keyboard_focus_starts_at_catalog_skip_link(page, localdeck_server):
    page.goto(localdeck_server)
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Ir para o catálogo")
    expect(skip).to_be_focused()
    assert skip.evaluate("node => getComputedStyle(node).outlineStyle") != "none"
