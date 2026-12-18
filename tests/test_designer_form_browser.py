"""Cross-window scope, form encoding and visible validation in the designer."""

from urllib.parse import parse_qs

from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import client as client


def test_designer_samples_omit_long_draft_and_current_keeps_all_items(live_page):
    page = open_editor(live_page)
    page.locator('#items').evaluate("""items => {
        for (let i = 1; i < 110; i++) items.append(items.firstElementChild.cloneNode(true));
        items.querySelectorAll('[name=description]').forEach((el, i) => el.value = 'Straße & ' + i);
    }""")
    with page.expect_response('**/designs/preview*', timeout=60000) as sample:
        page.locator('#design-open').click()
    assert sample.value.ok
    fields = parse_qs(sample.value.request.post_data)
    assert fields['design_sample'] == ['short']
    assert {'language', 'issue_date', 'due_date'} <= fields.keys()
    assert not {'description', 'quantity', 'item_discount', 'buyer_name', 'revision_ticket'} & fields.keys()
    with page.expect_response('**/designs/preview*', timeout=60000) as current:
        page.locator('#design-sample').select_option('current')
    assert current.value.ok
    request = current.value.request
    assert request.headers['content-type'].startswith('application/x-www-form-urlencoded')
    fields = parse_qs(request.post_data, keep_blank_values=True)
    assert fields['description'] == [f'Straße & {i}' for i in range(110)]
    assert len(fields['item_discount_reason']) == 110


def test_designer_color_error_tracks_the_visible_text(live_page):
    from playwright.sync_api import expect

    page = open_editor(live_page)
    page.locator('#design-open').click()
    color = page.locator('#design-color-text')
    expect(page.locator('#design-save')).to_be_enabled()
    original = color.input_value()
    color.fill('#xy')
    page.locator('[data-module=header]').click()
    page.locator('#design-back').click()
    expect(color).to_have_value('#xy')
    expect(color).to_have_attribute('aria-invalid', 'true')
    page.locator('#design-save').click()
    expect(color).to_be_focused()
    expect(page.locator('#design-error')).to_be_visible()
    color.fill(original)
    expect(color).not_to_have_attribute('aria-invalid', 'true')
    expect(page.locator('#design-error')).to_be_hidden()
    page.locator('#design-save').click()
    expect(page.locator('#invoice-designer')).to_be_hidden()


def test_designer_accepts_local_directory_move_but_detects_stale_window(live_page):
    from playwright.sync_api import expect

    page = open_editor(live_page)
    old_scope = page.evaluate('window.ISSUER_SCOPE')
    page.locator('[name=note]').fill('Keep this draft')
    page.locator('#settings-toggle').click()
    page.locator('#data-dir-input').fill('')
    with page.expect_response('**/data-dir*') as move:
        page.locator('.datadir-form').evaluate('el => el.requestSubmit()')
    assert move.value.ok
    page.wait_for_function('previous => window.ISSUER_SCOPE !== previous', arg=old_scope)
    page.locator('#settings-toggle').click()
    page.locator('#design-open').click()
    expect(page.locator('#design-save')).to_be_enabled()
    expect(page.locator('#design-error')).to_be_hidden()
    page.locator('#design-close').click()
    expect(page.locator('[name=note]')).to_have_value('Keep this draft')
    # A tab that did not perform the move must still refuse the new directory.
    page.evaluate('scope => window.ISSUER_SCOPE = scope', old_scope)
    page.locator('#design-open').click()
    expect(page.locator('#design-reload')).to_be_visible()
    expect(page.locator('#design-save')).to_be_disabled()
