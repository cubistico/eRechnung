"""BT-30 and BT-33 belong to the seller in both supported CII profiles."""

import pytest
from lxml import etree
from test_xml import make_data

from zugferd import build_xml, validate_schematron, validate_xml_bytes

NS = {"ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"}


@pytest.mark.parametrize("profile", ["en16931", "xrechnung"])
@pytest.mark.parametrize("language, label", [("de", "Geschäftsführung"), ("en", "Managing directors")])
def test_seller_legal_information(profile, language, label):
    data = make_data()
    data["invoice"].update(profile=profile, language=language)
    data["seller"].update(
        legal_form="GmbH", registered_office="Dachau", register_court="Amtsgericht München",
        register_number=" HRB 123456 ", managing_directors="Alex Weiß & Kim Müller",
        legal_extra="Vermerk <A> & B",
    )
    xml = build_xml(data)
    seller = etree.fromstring(xml).find(".//ram:SellerTradeParty", NS)
    registration = seller.find("ram:SpecifiedLegalOrganization/ram:ID", NS)
    assert registration.text == "HRB 123456"
    assert "schemeID" not in registration.attrib
    description = seller.findtext("ram:Description", namespaces=NS)
    assert label in description
    for key in ("legal_form", "registered_office", "register_court", "managing_directors", "legal_extra"):
        assert data["seller"][key] in description
    assert registration.text not in description
    ok, messages = validate_xml_bytes(xml)
    assert ok, messages
    result = validate_schematron(xml)
    assert result["available"] and result["ok"] is True, result
    assert result["xrechnung"] == (profile == "xrechnung")


@pytest.mark.parametrize("fields, has_number, has_details", [
    ({}, False, False),
    ({"register_number": "  ", "register_court": " ", "legal_extra": "\n"}, False, False),
    ({"register_number": "HRB 12"}, True, False),
    ({"legal_extra": "Zusatz"}, False, True),
])
def test_optional_seller_legal_elements_are_independent(fields, has_number, has_details):
    data = make_data()
    data["seller"].update(fields)
    seller = etree.fromstring(build_xml(data)).find(".//ram:SellerTradeParty", NS)
    assert (seller.find("ram:SpecifiedLegalOrganization", NS) is not None) == has_number
    assert (seller.find("ram:Description", NS) is not None) == has_details
