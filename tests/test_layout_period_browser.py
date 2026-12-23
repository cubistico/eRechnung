from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import client as client


def test_designer_samples_keep_the_period_typed_on_the_invoice(live_page):
    from playwright.sync_api import expect

    page = open_editor(live_page)
    page.locator('[name=service_start]').fill('2026-08-03')
    page.locator('[name=service_end]').fill('2026-08-29')
    page.locator('#design-open').click()
    preview = page.frame_locator('#design-frame').locator('.page-text').first
    expect(preview).to_contain_text('03.08.2026')
    page.locator('[data-module="details"]').click()
    with page.expect_response('**/designs/preview*') as response:
        page.locator('#design-service-position').select_option('after_note')
    assert response.value.ok
    page.locator('#design-back').click()
    for sample in ('long', 'current'):
        with page.expect_response('**/designs/preview*') as response:
            page.locator('#design-sample').select_option(sample)
        assert response.value.ok
        assert '29.08.2026' in response.value.text()
        expect(preview).to_contain_text('29.08.2026')
