"""Kuratierte Neuerungen. ID nur bei neuen Hinweisen ändern, nicht pro Build.

Die angezeigte Version stammt aus version.py; die ID bleibt bei Patch-Releases
gleich, damit bereits gelesene Hinweise nicht erneut erscheinen. Nur für größere
Feature-Releases auto_open ausdrücklich auf True setzen; sonst bleiben Hinweise
manuell erreichbar. ANNOUNCEMENT = None deaktiviert auch den Menüeintrag.
"""
from typing import Any

ANNOUNCEMENT: dict[str, Any] | None = {
    "id": "company-details-and-footers",
    "auto_open": False,
    "items": [
        {
            "icon": "invoice",
            "title": {"de": "Gesellschaftsangaben pro Aussteller", "en": "Company details for each issuer"},
            "text": {
                "de": "Unter „Stammdaten“ kannst du Sitz, Registerdaten und Geschäftsführung einmal eintragen. eRechnung übernimmt die Angaben ins PDF und in die XML-Datei.",
                "en": "Enter the registered office, registration details and directors once in the sender details. eRechnung includes them in both the PDF and the XML file.",
            },
        },
        {
            "icon": "brush",
            "title": {"de": "Mehr Platz in der Fußzeile", "en": "More room in the footer"},
            "text": {
                "de": "Im Designer kannst du jetzt vier Spalten wählen. Bei zwei Spalten kannst du die Bankdaten linksbündig setzen und einzeln beschriften.",
                "en": "You can now use a four-column footer. With two columns, you can align your bank details to the left and give each one a label.",
            },
        },
        {
            "icon": "archive",
            "title": {"de": "Deine Vorlagen bleiben erhalten", "en": "Keep your existing layouts"},
            "text": {
                "de": "Wähle unter „Seitenfußzeile“ die Option „Neue Fußzeile ausprobieren“. Erst beim Speichern übernimmst du das neue Layout. Archivierte Rechnungen bleiben unverändert.",
                "en": "Choose “Try the new footer” under “Page footer” to preview the changes. The new layout takes effect when you save. Archived invoices stay as they are.",
            },
        },
    ],
}
