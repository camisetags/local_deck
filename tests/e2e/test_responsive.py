from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCREENSHOTS = ROOT / "tests/e2e/screenshots"


def load_library(page, url):
    page.goto(url)
    page.get_by_role("button", name="Carregar minhas curtidas").click()


def screenshot(page, name):
    SCREENSHOTS.mkdir(exist_ok=True)
    page.screenshot(path=SCREENSHOTS / name, full_page=True)


def within_viewport(page):
    script = "els => els.every(e => e.getBoundingClientRect().right <= innerWidth)"
    return page.locator(".workspace, .catalog, .transfer-deck, .track-table").evaluate_all(script)


@pytest.mark.parametrize("width,height", [(390, 844), (768, 900), (1440, 900)])
def test_layout_has_no_horizontal_overflow(page, localdeck_server, width, height):
    page.set_viewport_size({"width": width, "height": height})
    load_library(page, localdeck_server)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert within_viewport(page)


def test_narrow_deck_uses_horizontal_transfer_ruler(page, localdeck_server):
    page.set_viewport_size({"width": 768, "height": 900})
    load_library(page, localdeck_server)
    ruler = page.locator(".deck-line").bounding_box()
    assert ruler and ruler["width"] > ruler["height"]


@pytest.mark.parametrize(
    "width,height,ratio", [(390, 844, 0.55), (768, 900, 0.55), (1440, 900, 0.9)]
)
def test_deck_is_proportional(page, localdeck_server, width, height, ratio):
    page.set_viewport_size({"width": width, "height": height})
    load_library(page, localdeck_server)
    deck = page.locator(".transfer-deck")
    assert deck.evaluate("e => getComputedStyle(e).position") == "sticky"
    assert deck.bounding_box()["height"] < height * ratio


def test_mobile_primary_action_keeps_comfortable_target(page, localdeck_server):
    page.set_viewport_size({"width": 390, "height": 844})
    load_library(page, localdeck_server)
    action = page.locator("#download-selected")
    assert action.bounding_box()["height"] >= 44
    assert action.evaluate("e => getComputedStyle(e).position") == "sticky"


def test_visual_matrix_captures_desktop_and_mobile(page, localdeck_server):
    page.set_viewport_size({"width": 1440, "height": 900})
    load_library(page, localdeck_server)
    screenshot(page, "task9-desktop.png")
    page.set_viewport_size({"width": 390, "height": 844})
    screenshot(page, "task9-mobile.png")
