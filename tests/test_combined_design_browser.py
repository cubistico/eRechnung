"""Exercise the combined layout controls across a full save and reload."""

from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import client as client


def test_layout_options_survive_reload(live_page):
    from playwright.sync_api import expect

    page = open_editor(live_page)
    page.locator('#design-open').click()
    page.locator('.design-local-fonts summary').click()
    values = {
        'body-font': 'Example Sans',
        'header-font': 'Example Serif',
        'footer-font': 'Example Mono',
        'return-line': 'Example & Co. · Testweg 1 · 10115 Berlin',
        'logo-offset': '-15',
        'body-pt': '11.5',
        'header-pt': '9',
        'footer-pt': '7.5',
    }
    for field in ('body-font', 'header-font', 'footer-font'):
        page.locator('#design-' + field).fill(values[field])
    for field in ('body-pt', 'header-pt', 'footer-pt'):
        page.locator('#design-' + field).select_option(values[field])
    page.locator('[data-module="header"]').click()
    page.locator('#design-pack-sender').check()
    page.locator('#design-hide-bill-to').check()
    page.locator('#design-hide-sender-name').check()
    for field in ('return-line', 'logo-offset'):
        page.locator('#design-' + field).fill(values[field])
    page.locator('#design-logo-offset').press('Tab')
    page.locator('#design-back').click()
    page.locator('[data-module="details"]').click()
    page.locator('#design-service-position').select_option('after_note')
    page.locator('#design-hide-due-with-terms').check()
    page.locator('#design-back').click()
    page.locator('[data-module="page_footer"]').click()
    page.locator('[data-property="page_footer_style"][data-value="columns"]').click()
    page.locator('#design-show-all-accounts').check()
    page.locator('#design-footer-spacing').select_option('tight')
    page.locator('#design-manage').click()
    page.locator('#design-name').fill('Example layout')
    with page.expect_response('**/designs/save*') as response:
        page.locator('#design-save').click()
    assert response.value.ok
    page.locator('#invoice-designer').wait_for(state='hidden')
    page.reload()
    page.locator('#design-open').click()
    for field, value in values.items():
        expect(page.locator('#design-' + field)).to_have_value(value)
    for field in ('hide-bill-to', 'hide-sender-name', 'hide-due-with-terms', 'pack-sender', 'show-all-accounts'):
        expect(page.locator('#design-' + field)).to_be_checked()
    expect(page.locator('#design-service-position')).to_have_value('after_note')
    expect(page.locator('#design-footer-spacing')).to_have_value('tight')
