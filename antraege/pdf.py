"""
PDF-Erzeugung für Ausnahmegenehmigungen.

Anforderung: "automatische Erstellung druckbarer Genehmigungen/PDFs pro
Fahrzeug". Wir erzeugen ein Sammel-PDF, das pro Fahrzeug eine eigene Seite
enthält (eine ausdruckbare Genehmigung je Kennzeichen). Genutzt wird reportlab,
da es ohne externe Systemabhängigkeiten auskommt.
"""

import os

from django.conf import settings
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def _zeichne_fahrzeugseite(c: canvas.Canvas, antrag, genehmigung, fahrzeug):
    """Zeichnet eine einzelne Genehmigungsseite für ein Fahrzeug."""
    breite, hoehe = A4
    links = 25 * mm
    y = hoehe - 30 * mm

    # Kopfzeile
    c.setFont("Helvetica-Bold", 16)
    c.drawString(links, y, "Veterinäramt – Ausnahmegenehmigung")
    y -= 8 * mm
    c.setFont("Helvetica", 10)
    c.drawString(links, y, "Tiertransport von Schlachtgeflügel im Krisenfall")
    y -= 6 * mm
    c.line(links, y, breite - links, y)
    y -= 12 * mm

    # Genehmigungs-Eckdaten
    def zeile(label, wert, abstand=7 * mm):
        nonlocal y
        c.setFont("Helvetica-Bold", 10)
        c.drawString(links, y, f"{label}:")
        c.setFont("Helvetica", 10)
        # Mehrzeilige Werte umbrechen.
        for i, teil in enumerate(str(wert).splitlines() or [""]):
            c.drawString(links + 45 * mm, y, teil)
            if i < len(str(wert).splitlines()) - 1:
                y -= 5 * mm
        y -= abstand

    zeile("Genehmigungsnummer", genehmigung.genehmigungsnummer)
    zeile("Erteilt am", genehmigung.erstellt_am.strftime("%d.%m.%Y %H:%M"))
    zeile("Antrag", f"#{antrag.pk}")
    zeile("Betrieb", f"{antrag.betrieb_name} (Betriebsnr. {antrag.betriebsnummer})")
    zeile("Betriebsadresse", antrag.betrieb_adresse)
    zeile("Tierart / Anzahl", f"{antrag.tierart} / {antrag.anzahl} Tiere")
    zeile("Verladeort", f"{antrag.verladeort_adresse}\n({antrag.verladeort_landkreis})")
    zeile("Zieladresse", f"{antrag.zieladresse}\n({antrag.ziel_landkreis})")

    # Fahrzeug hervorheben (jede Seite = ein Fahrzeug)
    y -= 4 * mm
    c.setFillColorRGB(0.92, 0.95, 1.0)
    c.rect(links, y - 18 * mm, breite - 2 * links, 18 * mm, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(links + 4 * mm, y - 8 * mm, f"Fahrzeug: {fahrzeug.kennzeichen}")
    c.setFont("Helvetica", 10)
    details = " | ".join(
        teil
        for teil in (fahrzeug.fahrzeugtyp, fahrzeug.fahrer_name)
        if teil
    )
    if details:
        c.drawString(links + 4 * mm, y - 14 * mm, details)
    y -= 28 * mm

    # Beprobungs-/Zustimmungsnachweis
    beprobung = getattr(antrag, "beprobung", None)
    if beprobung:
        zeile("Laborergebnis", beprobung.get_ergebnis_display())
    kreise = ", ".join(str(z.landkreis) for z in antrag.zustimmungen.all())
    zeile("Zustimmende Behörden", kreise or "—")

    # Fußzeile / Unterschriftenfeld
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(
        links,
        25 * mm,
        "Maschinell erstellt. Gültig im Rahmen der tierseuchenrechtlichen Anordnungen.",
    )
    c.line(links, 18 * mm, links + 60 * mm, 18 * mm)
    c.setFont("Helvetica", 9)
    c.drawString(links, 13 * mm, "Veterinäramt – Unterschrift / Dienstsiegel")


def erzeuge_genehmigungs_pdf(antrag, genehmigung) -> str:
    """Erzeugt das Genehmigungs-PDF (eine Seite je Fahrzeug) und speichert es.

    Rückgabe: der zu MEDIA_ROOT relative Pfad, der im FileField hinterlegt wird.
    """
    relpfad = os.path.join("genehmigungen", f"{genehmigung.genehmigungsnummer}.pdf")
    vollpfad = os.path.join(settings.MEDIA_ROOT, relpfad)
    os.makedirs(os.path.dirname(vollpfad), exist_ok=True)

    c = canvas.Canvas(vollpfad, pagesize=A4)

    fahrzeuge = list(antrag.fahrzeuge.all())
    if not fahrzeuge:
        # Falls (unerwartet) kein Fahrzeug erfasst wurde, dennoch ein Deckblatt.
        class _Dummy:
            kennzeichen = "— kein Fahrzeug erfasst —"
            fahrzeugtyp = ""
            fahrer_name = ""

        fahrzeuge = [_Dummy()]

    for fahrzeug in fahrzeuge:
        _zeichne_fahrzeugseite(c, antrag, genehmigung, fahrzeug)
        c.showPage()  # nächste Seite = nächstes Fahrzeug

    c.save()
    return relpfad
