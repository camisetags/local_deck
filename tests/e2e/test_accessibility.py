import re

from playwright.sync_api import expect


def load_library(page, url):
    page.goto(url)
    page.get_by_role("button", name="Carregar minhas curtidas").click()


def tab_to(page, element_id, limit=20):
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate("id => document.activeElement?.id === id", element_id):
            return
    raise AssertionError(f"#{element_id} não foi alcançado por Tab")


def rgba(value):
    channels = [float(channel) for channel in re.findall(r"[\d.]+", value)]
    scale = 255 if value.startswith("color(srgb") else 1
    alpha = channels[3] if len(channels) > 3 else 1
    return tuple(channel * scale for channel in channels[:3]) + (alpha,)


def linear(channel):
    value = channel / 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    red, green, blue = (linear(channel) for channel in color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def composite(foreground, background):
    front, back = rgba(foreground), rgba(background)
    return tuple(front[index] * front[3] + back[index] * (1 - front[3]) for index in range(3))


def contrast(foreground, background):
    low, high = sorted(
        (luminance(composite(foreground, background)), luminance(rgba(background)[:3]))
    )
    return (high + 0.05) / (low + 0.05)


def test_reduced_motion_disables_playhead_transition(page, localdeck_server):
    page.emulate_media(reduced_motion="reduce")
    page.goto(localdeck_server)
    values = page.locator(".playhead").evaluate(
        "e => [getComputedStyle(e).transitionDuration, getComputedStyle(e).animationDuration]"
    )
    assert values == ["0s", "0s"]


def test_download_action_has_visible_keyboard_focus(page, localdeck_server):
    load_library(page, localdeck_server)
    page.get_by_role("checkbox", name="Selecionar After Dark").check()
    tab_to(page, "download-selected")
    button = page.get_by_role("button", name="Baixar 1 selecionada")
    expect(button).to_be_focused()
    assert button.evaluate("e => getComputedStyle(e).outlineWidth") != "0px"


def test_track_checkboxes_have_accessible_names(page, localdeck_server):
    load_library(page, localdeck_server)
    checkboxes = page.get_by_role("checkbox")
    expect(checkboxes).to_have_count(3)
    labels = checkboxes.evaluate_all("nodes => nodes.map(node => node.getAttribute('aria-label'))")
    assert all(label and label.startswith("Selecionar ") for label in labels)


def test_sync_dialog_opens_and_restores_focus_by_keyboard(page, localdeck_server):
    load_library(page, localdeck_server)
    tab_to(page, "sync-new")
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog", name="Confirmar sincronização")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Sincronizar novas")).to_be_focused()


def test_primary_action_text_meets_wcag_aa(page, localdeck_server):
    page.goto(localdeck_server)
    colors = page.locator("#load-library").evaluate(
        "e => [getComputedStyle(e).color, getComputedStyle(e).backgroundColor]"
    )
    assert contrast(*colors) >= 4.5


def test_table_header_text_meets_wcag_aa(page, localdeck_server):
    load_library(page, localdeck_server)
    colors = page.locator(".track-table th").first.evaluate(
        "e => [getComputedStyle(e).color, getComputedStyle(e.closest('.catalog')).backgroundColor]"
    )
    assert contrast(*colors) >= 4.5


def test_dynamic_regions_expose_accessible_status(page, localdeck_server):
    page.goto(localdeck_server)
    assert page.locator("#queue").get_attribute("aria-live") == "polite"
    assert page.locator("#summary").get_attribute("aria-live") == "polite"
    assert page.locator("#error-message").get_attribute("role") == "alert"


def test_reconnection_status_is_not_a_nested_live_region(page, localdeck_server):
    page.goto(localdeck_server)
    nested = page.locator("#queue [aria-live], #queue [role='status']")
    assert page.locator("#queue").get_attribute("aria-live") == "polite"
    assert nested.count() == 0
