"""New invoices, previous archives and unavailable locations."""
import pytest
from helpers import export_invoice
from test_issuer_profiles import FORM, YEAR, number_on_page
from test_issuer_profiles import client as client
from test_issuer_profiles import fast_generation as fast_generation

import app


def choose(client, folder, yearly=True):
    return client.post("/invoice-dir", data={"invoice_dir": str(folder), "invoice_yearly": "1" if yearly else ""},
                       headers={"X-Requested-With": "fetch"}).json["ok"]


def test_yearly_custom_archive_and_legacy(client, fast_generation, tmp_path):
    assert export_invoice(client, data=FORM).status_code == 200
    old = app.OUTPUT_DIR / f'Invoice_{FORM["number"]}.pdf'
    original = old.read_bytes()
    target = tmp_path / "Documents"
    target.mkdir()
    assert choose(client, target)
    data = FORM | {"number": f"{YEAR}-012", "profile": "xrechnung"}
    assert export_invoice(client, data=data).status_code == 200
    pdf = target / str(YEAR) / f'Invoice_{data["number"]}.pdf'
    assert all(pdf.with_suffix(ext).is_file() for ext in (".pdf", ".json", ".xml"))
    assert choose(client, "", False)
    assert number_on_page(client) == f"{YEAR}-013"
    assert client.get("/archive/preview/" + pdf.name).data == pdf.read_bytes()
    assert client.get("/archive/preview/" + old.name).data == original
    assert export_invoice(client, data=data).status_code == 200
    assert not (app.OUTPUT_DIR / pdf.name).exists()
    assert old.read_bytes() == original


@pytest.mark.parametrize("custom", [True, False])
def test_year_uses_invoice_date(client, fast_generation, tmp_path, custom):
    assert choose(client, tmp_path if custom else "")
    data = FORM | {"issue_date": "2024-01-01", "due_date": "2024-02-01", "number": "2024-019"}
    assert export_invoice(client, data=data).status_code == 200
    assert ((tmp_path if custom else app.OUTPUT_DIR) / "2024/Invoice_2024-019.pdf").is_file()


def test_unavailable_or_linked_year_never_falls_back(client, fast_generation, tmp_path):
    assert not choose(client, app.DATA_DIR)
    assert not choose(client, "relative")
    external = tmp_path / "invoices"
    external.mkdir()
    assert choose(client, external)
    external.rmdir()
    assert export_invoice(client, data=FORM).status_code == 409
    external.mkdir()
    (external / str(YEAR)).symlink_to(tmp_path)
    assert export_invoice(client, data=FORM).status_code == 409
    assert not list(tmp_path.rglob("*.pdf"))


def test_flat_mixed_folder(client, fast_generation, tmp_path):
    target = tmp_path / "Documents"
    target.mkdir()
    (target / "unrelated.json").write_text("{}")
    assert choose(client, target, False)
    assert export_invoice(client, data=FORM).status_code == 200
    assert (target / f'Invoice_{FORM["number"]}.pdf').exists()
    assert (target / "unrelated.json").read_text() == "{}"


def test_revision_stays_with_initial_invoice(client, fast_generation, tmp_path):
    from test_invoice_revisions import SOURCE, begin, save

    from invoice_revisions import versions

    target = tmp_path / "Documents"
    target.mkdir()
    assert choose(client, target)
    assert export_invoice(client, data=FORM).status_code == 200
    assert choose(client, "", False)
    assert save(client, begin(client), description="Revised").status_code == 200
    assert len(versions(target / str(YEAR), SOURCE)) == 1
    assert not (app.OUTPUT_DIR / SOURCE).exists()
