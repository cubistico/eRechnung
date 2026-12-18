"""Designer previews and logo edits must preserve archived invoice context."""
import io
import json
from urllib.parse import parse_qs, urlparse

import pytest
from helpers import export_invoice
from lxml import html
from pypdf import PdfReader
from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor, submit_invoice
from test_invoice_revisions import SOURCE, begin
from test_issuer_profiles import FORM, SELLER, add_issuer
from test_issuer_profiles import client as client
from test_issuer_profiles import fast_generation as fast_generation

import app as m
import invoice_design as design
from zugferd import render_html_pdf


def preview_form(client, *, revision=True):
    m._write_json(m.SELLER_FILE, SELLER | {'logo': design.preview_logo('square')})
    assert export_invoice(client, data=FORM).status_code == 200
    editor_url = begin(client, acknowledged=revision)
    fields = FORM | {key: values[0] for key, values in parse_qs(urlparse(editor_url).query).items()}
    state = client.get('/designs').json
    return fields | {'design_scope': state['scope'], 'design': json.dumps(design.DEFAULT),
                     'design_sample': 'current', 'design_logo': 'issuer', '_full': 'designer'}


@pytest.mark.parametrize('format', ('html', 'pages', 'pdf'))
def test_current_designer_preview_preserves_archived_seller(client, fast_generation, monkeypatch, format):
    fields = preview_form(client)
    archived = json.loads((m.OUTPUT_DIR / SOURCE).with_suffix('.json').read_bytes())
    current = m.load_seller() | {'address_line': 'New address after original invoice', 'logo': design.preview_logo('wide')}
    m._write_json(m.SELLER_FILE, current)
    expected = client.post('/preview-html', data=fields)
    assert expected.status_code == 200
    assert SELLER['address_line'] in expected.text and current['address_line'] not in expected.text
    assert archived['seller']['logo'] in expected.text and current['logo'] not in expected.text
    before = m.SELLER_FILE.read_bytes()
    # Real PDF rendering for the preview; only initial archive creation is stubbed.
    monkeypatch.setattr(m, 'render_html_pdf', render_html_pdf)
    if format != 'html':
        fields[f'design_{format}'] = '1'
    response = client.post('/designs/preview', data=fields)
    assert response.status_code == 200
    if format == 'html':
        assert response.text == expected.text
    else:
        text = (' '.join(page.extract_text() for page in PdfReader(io.BytesIO(response.data)).pages)
                if format == 'pdf' else html.fromstring(response.data).text_content())
        assert SELLER['address_line'] in text and current['address_line'] not in text
        assert FORM['number'] in text
    assert m.SELLER_FILE.read_bytes() == before
    assert json.loads((m.OUTPUT_DIR / SOURCE).with_suffix('.json').read_bytes()) == archived


def test_current_designer_preview_preserves_correction_reference(client, fast_generation):
    fields = preview_form(client, revision=False) | {'ref_number': 'Wrong reference', 'ref_date': '2000-01-01'}
    expected = client.post('/preview-html', data=fields)
    response = client.post('/designs/preview', data=fields)
    assert expected.status_code == response.status_code == 200
    assert 'Wrong reference' not in expected.text
    assert response.text == expected.text


@pytest.mark.parametrize('revision', (False, True))
@pytest.mark.parametrize('sample', ('short', 'long'))
def test_designer_samples_do_not_inherit_archived_invoice_context(client, fast_generation, revision, sample):
    fields = preview_form(client, revision=revision) | {'design_sample': sample}
    current = m.load_seller() | {'address_line': 'Current studio address', 'logo': design.preview_logo('wide')}
    m._write_json(m.SELLER_FILE, current)
    response = client.post('/designs/preview', data=fields)
    assert response.status_code == 200
    page = html.fromstring(response.data)
    assert 'INVOICE No. 2026-001' in page.xpath('//*[contains(@class, "invoice-line")]')[0].text_content()
    assert FORM['number'] not in page.text_content()
    assert current['address_line'] in page.text_content() and SELLER['address_line'] not in page.text_content()
    assert page.xpath('//div[@class="brand-mark"]/img/@src') == [current['logo']]


@pytest.mark.parametrize('invalid', ('forged', 'changed_source', 'other_issuer', 'other_session'))
def test_current_designer_preview_rejects_invalid_revision_context(client, fast_generation, invalid):
    fields = preview_form(client)
    if invalid == 'forged':
        fields['revision_ticket'] += 'forged'
    elif invalid == 'changed_source':
        source = m.OUTPUT_DIR / SOURCE
        source.write_bytes(source.read_bytes() + b'changed')
    elif invalid == 'other_issuer':
        fields['issuer'], _ = add_issuer(client)
    else:
        client = m.app.test_client()
    response = client.post('/designs/preview', data=fields)
    assert response.status_code == 409


@pytest.mark.parametrize('action', ('upload', 'remove'))
def test_revision_export_succeeds_after_designer_logo_change(client, live_page, fast_generation, action):
    from playwright.sync_api import expect

    if action == 'remove':
        m._write_json(m.SELLER_FILE, SELLER | {'logo': design.preview_logo('square')})
    assert export_invoice(client, data=FORM).status_code == 200
    archived = json.loads((m.OUTPUT_DIR / SOURCE).with_suffix('.json').read_bytes())
    page, base = live_page
    fields = {'issuer': 'default', 'filename': SOURCE}
    response = page.request.post(base + '/archive/revise', form=fields, headers={'X-Requested-With': 'fetch'})
    assert response.status == 428
    response = page.request.post(base + '/archive/revise', form=fields, headers={
        'X-Requested-With': 'fetch', 'X-Change-Confirmation': response.json()['confirmation']['token'],
        'X-Change-Acknowledged': '1'})
    assert response.status == 200
    page = open_editor(live_page, response.json()['url'])
    before = page.locator('#settings-form [name="seller_revision"]').input_value()
    page.locator('#design-open').click()
    expect(page.locator('#design-save')).to_be_enabled()
    if action == 'upload':
        raw = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 40"><rect width="100" height="40" fill="#315c85"/></svg>'
        page.locator('#design-logo-file').set_input_files({'name': 'example.svg', 'mimeType': 'image/svg+xml', 'buffer': raw})
    else:
        page.locator('#design-logo-remove').click()
    expect(page.locator('#change-confirmation')).to_be_visible()
    page.locator('#change-confirm-button').click()
    expect(page.locator('#design-logo-status')).not_to_be_empty()
    page.locator('#design-close').click()
    expect(page.locator('#settings-form [name="seller_revision"]')).to_have_value(before)
    assert m.seller_revision(m.load_seller()) != before
    page.locator('#invoice-form [name="description"]').fill('Corrected description')
    assert submit_invoice(page) == 200
    exported = json.loads((m.OUTPUT_DIR / SOURCE).with_suffix('.json').read_bytes())
    assert exported['items'][0]['description'] == 'Corrected description'
    assert exported['seller'] == archived['seller']
    assert m.load_seller().get('logo', '') != archived['seller'].get('logo', '')
