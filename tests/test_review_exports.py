"""Cross-check correction sources, XRechnung downloads and failed exports."""

import io
import json
from zipfile import ZipFile

import pytest
from helpers import confirmed_post, export_invoice
from test_archive_integrity import adjustment
from test_invoice_inputs import injected
from test_invoice_revisions import SOURCE, files
from test_issuer_profiles import FORM
from test_issuer_profiles import client as client
from test_issuer_profiles import fast_generation as fast_generation

import app as m
from zugferd import extract_xml_from_pdf


@pytest.mark.parametrize("profile", ["en16931", "xrechnung"])
@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("kind", ["381", "384"])
def test_conflicting_original_is_rejected_on_open_and_on_submit(client, fast_generation, profile, legacy, kind):
    assert export_invoice(client, data=FORM | {"profile": profile}).status_code == 200
    sidecar = (m.OUTPUT_DIR / SOURCE).with_suffix(".json")
    original = json.loads(sidecar.read_bytes())
    if legacy:
        original.pop("_archive")
        sidecar.write_text(json.dumps(original), encoding="utf-8")
    fields = adjustment(client, kind)
    original["items"][0]["unit_price"] = "5000"
    sidecar.write_text(json.dumps(original), encoding="utf-8")
    before = files(m.DATA_DIR)
    response = client.get("/", query_string={"correction_source": SOURCE, "doc_type": kind})
    assert response.status_code == 409 and b'id="invoice-form"' not in response.data
    assert confirmed_post(client, "/generate", data=fields).status_code == 409
    assert files(m.DATA_DIR) == before


@pytest.mark.parametrize("problem", ["missing_xml", "other_xml", "other_pdf", "other_json", "missing_json"])
def test_bundle_requires_matching_documents(client, fast_generation, problem):
    assert export_invoice(client, data=FORM | {"profile": "xrechnung"}).status_code == 200
    pdf = m.OUTPUT_DIR / SOURCE
    path = pdf.with_suffix("." + problem.split("_")[1])
    if problem.startswith("missing"):
        path.unlink()
    elif problem == "other_json":
        data = json.loads(path.read_bytes())
        data["buyer"]["name"] = "Unexpected"
        path.write_text(json.dumps(data), encoding="utf-8")
    else:
        path.write_bytes(b"Unrelated file")
    response = client.get("/download-zip/" + SOURCE)
    assert response.status_code == 409 and response.mimetype != "application/zip"
    assert "XRechnung" in response.text and path.name in response.text


def test_legacy_bundle_still_checks_the_actual_xml(client, fast_generation):
    assert export_invoice(client, data=FORM | {"profile": "xrechnung"}).status_code == 200
    xml = (m.OUTPUT_DIR / SOURCE).with_suffix(".xml")
    path = xml.with_suffix(".json")
    original = json.loads(path.read_bytes())
    original.pop("_archive")
    path.write_text(json.dumps(original), encoding="utf-8")
    response = client.get("/download-zip/" + SOURCE)
    assert response.status_code == 200
    with ZipFile(io.BytesIO(response.data)) as bundle:
        assert bundle.read(xml.name) == xml.read_bytes()
    xml.write_bytes(b"<unrelated/>")
    assert client.get("/download-zip/" + SOURCE).status_code == 409


@pytest.mark.parametrize("profile", ["en16931", "xrechnung"])
def test_currency_is_normalized_and_validation_errors_preserve_draft(client, profile):
    invalid = FORM | {"currency": "ZZZ", "profile": profile, "note": "Still editing"}
    response = export_invoice(client, data=invalid)
    assert response.status_code == 422
    assert injected(response, "SUBMITTED_FORM")["note"] == ["Still editing"]
    assert injected(response, "FORM_ERRORS")[0]["field"] == "currency"
    assert not list(m.OUTPUT_DIR.iterdir())
    assert export_invoice(client, data=invalid | {"currency": " usd "}).status_code == 200
    pdf = m.OUTPUT_DIR / SOURCE
    xml = pdf.with_suffix(".xml").read_bytes() if profile == "xrechnung" else extract_xml_from_pdf(pdf.read_bytes())
    assert b">USD<" in xml
    assert json.loads(pdf.with_suffix(".json").read_bytes())["invoice"]["currency"] == "USD"


@pytest.mark.parametrize("country,state,expected", [
    ("US", "CA", "CA"), ("DE", "CA", ""), ("CA", "CA", ""), ("AU", "VIC", "VIC"), ("CA", "QC", "QC"),
])
def test_state_must_belong_to_current_country(country, state, expected):
    assert m.buyer_from_form({"buyer_country": country, "buyer_state": state})["state"] == expected
