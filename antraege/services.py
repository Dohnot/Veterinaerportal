"""
Workflow-/Service-Schicht des Veterinärportals.

Warum eine eigene Schicht?
Die Views (HTTP) und das Admin sollen NICHT die Geschäftslogik enthalten,
sondern nur Eingaben entgegennehmen und an klar benannte Funktionen delegieren.
Das hält die Logik testbar, wiederverwendbar und an EINER Stelle. Sämtliche
Statusübergänge des Vorgangs laufen über die hier definierten Funktionen.

Zentrale Abläufe:
  * antrag_initialisieren()    – nach Antragseingang: Ordner, Beprobung,
                                 Zustimmungen anlegen, Generalgenehmigungen
                                 erkennen, E-Mails an Behörden versenden.
  * zustimmung_setzen()        – Entscheidung einer Behörde verbuchen.
  * laborergebnis_setzen()     – Laborergebnis verbuchen.
  * pruefe_und_finalisiere()   – Kernregel: sind alle Bedingungen erfüllt,
                                 Genehmigung + Rechnung erzeugen; bei
                                 Ablehnung/positivem Befund Antrag ablehnen.
"""

import logging
import os
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import emails
from .models import (
    Ausnahmegenehmigung,
    Beprobung,
    Behoerdenzustimmung,
    Generalgenehmigung,
    Rechnung,
    Transportantrag,
    Vorgangsereignis,
)
from .pdf import erzeuge_genehmigungs_pdf

logger = logging.getLogger("antraege")

# Pauschale Gebühr je erteilter Genehmigung (vereinfacht; real: Gebührenordnung).
GEBUEHR_PRO_GENEHMIGUNG = Decimal(os.environ.get("GEBUEHR_EUR", "85.00"))


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------
def ereignis(antrag: Transportantrag, beschreibung: str, akteur: str = "System"):
    """Schreibt einen Audit-Log-Eintrag und loggt ihn zusätzlich."""
    Vorgangsereignis.objects.create(
        antrag=antrag, beschreibung=beschreibung, akteur=akteur
    )
    logger.info("Antrag #%s: %s (%s)", antrag.pk, beschreibung, akteur)


def vorgangsordner_pfad(antrag: Transportantrag) -> str:
    """Pfad der automatisch angelegten Ordnerstruktur für einen Vorgang."""
    return os.path.join(settings.MEDIA_ROOT, "vorgaenge", f"antrag_{antrag.pk}")


def lege_ordnerstruktur_an(antrag: Transportantrag):
    """Legt bei Antragseingang automatisch eine Ordnerstruktur an.

    Erfüllt den Automatisierungsansatz "automatisches Anlegen von
    Ordnerstrukturen bei Antragseingang". Unterordner trennen Dokumenttypen.
    """
    basis = vorgangsordner_pfad(antrag)
    for unterordner in ("beprobung", "zustimmungen", "genehmigungen", "rechnung"):
        os.makedirs(os.path.join(basis, unterordner), exist_ok=True)
    return basis


def naechste_laufnummer(praefix: str, modellfeld) -> str:
    """Erzeugt eine fortlaufende Nummer im Format ``PRAEFIX-JAHR-00001``.

    Vermeidet die fehleranfällige Pflege in Excel-Listen, indem die Nummer aus
    dem Datenbestand abgeleitet wird.
    """
    jahr = timezone.now().year
    # Wir zählen die im laufenden Jahr bereits vergebenen Nummern und zählen 1 hoch.
    anzahl = modellfeld.filter(erstellt_am__year=jahr).count()
    return f"{praefix}-{jahr}-{anzahl + 1:05d}"


# ---------------------------------------------------------------------------
# 1) Antragseingang initialisieren
# ---------------------------------------------------------------------------
@transaction.atomic
def antrag_initialisieren(antrag: Transportantrag):
    """Wird unmittelbar nach dem Anlegen eines Antrags aufgerufen.

    Schritte:
      1. Ordnerstruktur anlegen.
      2. Beprobung anlegen (Status offen).
      3. Für jeden beteiligten Landkreis eine Zustimmung anlegen.
      4. Vorhandene Generalgenehmigungen erkennen -> Zustimmung automatisch.
      5. An die übrigen Behörden E-Mails mit Entscheidungslink versenden.
      6. Status auf "Wartet auf Zustimmungen/Labor" setzen.
    """
    ereignis(antrag, "Antrag eingegangen und Vorgang initialisiert.")
    lege_ordnerstruktur_an(antrag)

    # (2) Beprobung anlegen – die Probenahme ist zunächst offen.
    Beprobung.objects.get_or_create(antrag=antrag)
    ereignis(antrag, "Beprobung angelegt (Probenahme offen).")

    # (3)+(4) Zustimmungen für alle beteiligten Kreise anlegen.
    _zustimmungen_anlegen(antrag)

    # (6) Status setzen: es wird sowohl auf Labor als auch auf Zustimmungen
    # gewartet – wir wählen den sprechenden Sammelstatus.
    antrag.status = Transportantrag.Status.WARTET_AUF_ZUSTIMMUNG
    antrag.save(update_fields=["status"])

    # (5) Direkt prüfen, ob durch Generalgenehmigungen evtl. schon alles erfüllt
    # ist (z. B. nur ein Kreis beteiligt und General­genehmigung vorhanden).
    pruefe_und_finalisiere(antrag)


def _rolle_fuer_landkreis(antrag: Transportantrag, landkreis_id: int) -> str:
    """Bestimmt, in welcher Rolle ein Kreis am Vorgang beteiligt ist."""
    if landkreis_id == antrag.verladeort_landkreis_id:
        return Behoerdenzustimmung.Rolle.VERLADEORT
    if landkreis_id == antrag.ziel_landkreis_id:
        return Behoerdenzustimmung.Rolle.ZIEL
    return Behoerdenzustimmung.Rolle.DURCHFAHRT


def _zustimmungen_anlegen(antrag: Transportantrag):
    """Legt je beteiligtem Landkreis eine Zustimmung an und verschickt Mails.

    Erkennt dabei gültige Generalgenehmigungen: existiert für Betriebsnummer +
    Kreis eine gültige Dauergenehmigung, gilt die Zustimmung automatisch als
    erteilt und es wird KEINE E-Mail versendet.
    """
    for landkreis in antrag.beteiligte_landkreise():
        rolle = _rolle_fuer_landkreis(antrag, landkreis.id)
        zustimmung, neu = Behoerdenzustimmung.objects.get_or_create(
            antrag=antrag, landkreis=landkreis, defaults={"rolle": rolle}
        )
        if not neu:
            continue

        # Generalgenehmigung prüfen.
        general = Generalgenehmigung.objects.filter(
            betriebsnummer=antrag.betriebsnummer,
            landkreis=landkreis,
            gueltig_bis__gte=timezone.localdate(),
        ).first()

        if general:
            zustimmung.status = Behoerdenzustimmung.Status.ZUGESTIMMT
            zustimmung.per_generalgenehmigung = True
            zustimmung.entschieden_am = timezone.now()
            zustimmung.kommentar = (
                f"Automatisch erteilt über Generalgenehmigung "
                f"{general.aktenzeichen or general.pk}."
            )
            zustimmung.save()
            ereignis(
                antrag,
                f"Zustimmung von {landkreis} automatisch über Generalgenehmigung erteilt.",
            )
        else:
            # E-Mail mit Entscheidungslink an die Behörde senden.
            emails.sende_zustimmungsanfrage(zustimmung)
            zustimmung.versendet_am = timezone.now()
            zustimmung.save(update_fields=["versendet_am"])
            ereignis(
                antrag,
                f"Zustimmungsanfrage per E-Mail an {landkreis} ({landkreis.email}) versendet.",
            )


# ---------------------------------------------------------------------------
# 2) Entscheidung einer Behörde verbuchen
# ---------------------------------------------------------------------------
@transaction.atomic
def zustimmung_setzen(
    zustimmung: Behoerdenzustimmung, zugestimmt: bool, kommentar: str = "", akteur: str = ""
):
    """Verbucht die Entscheidung einer Behörde (aus dem E-Mail-Link).

    Nach dem Setzen wird sofort geprüft, ob der Vorgang abgeschlossen werden
    kann (alle Zustimmungen + negatives Labor) oder ob er durch eine Ablehnung
    final abgelehnt ist.
    """
    zustimmung.status = (
        Behoerdenzustimmung.Status.ZUGESTIMMT
        if zugestimmt
        else Behoerdenzustimmung.Status.ABGELEHNT
    )
    zustimmung.kommentar = kommentar
    zustimmung.entschieden_am = timezone.now()
    zustimmung.save()

    akteur = akteur or str(zustimmung.landkreis)
    entscheidung = "zugestimmt" if zugestimmt else "ABGELEHNT"
    ereignis(zustimmung.antrag, f"{zustimmung.landkreis} hat {entscheidung}.", akteur)

    # Antragsteller über die Einzelentscheidung informieren.
    emails.sende_statusupdate_an_antragsteller(
        zustimmung.antrag,
        betreff=f"Entscheidung von {zustimmung.landkreis}",
        nachricht=f"{zustimmung.landkreis} hat den Transport {entscheidung}.",
    )

    pruefe_und_finalisiere(zustimmung.antrag)


# ---------------------------------------------------------------------------
# 3) Laborergebnis verbuchen
# ---------------------------------------------------------------------------
@transaction.atomic
def laborergebnis_setzen(
    beprobung: Beprobung, ergebnis: str, labor_name: str = "", akteur: str = "Labor"
):
    """Verbucht das Laborergebnis und prüft anschließend den Gesamtstatus."""
    beprobung.ergebnis = ergebnis
    beprobung.status = Beprobung.Status.ERGEBNIS_VORHANDEN
    beprobung.ergebnisdatum = timezone.localdate()
    if labor_name:
        beprobung.labor_name = labor_name
    beprobung.save()

    ereignis(
        beprobung.antrag,
        f"Laborergebnis erfasst: {beprobung.get_ergebnis_display()}.",
        akteur,
    )
    pruefe_und_finalisiere(beprobung.antrag)


# ---------------------------------------------------------------------------
# 4) Kernregel: prüfen und ggf. finalisieren
# ---------------------------------------------------------------------------
@transaction.atomic
def pruefe_und_finalisiere(antrag: Transportantrag):
    """Zentrale Entscheidungsregel des Workflows.

    - Wurde IRGENDEINE Zustimmung abgelehnt ODER ist das Labor positiv
      -> Antrag ablehnen.
    - Liegen ALLE Zustimmungen vor UND ist das Labor negativ
      -> Ausnahmegenehmigung + Rechnung erzeugen, Antrag genehmigen.
    - Sonst: weiter warten (Status sprechend setzen).
    """
    if antrag.ist_abgeschlossen:
        return  # Bereits final – nichts zu tun.

    # frische Daten aus der DB (z. B. Beprobung) sicherstellen
    antrag.refresh_from_db()

    # --- Ablehnungsfälle --------------------------------------------------
    abgelehnte = antrag.zustimmungen.filter(
        status=Behoerdenzustimmung.Status.ABGELEHNT
    )
    beprobung = getattr(antrag, "beprobung", None)
    labor_positiv = beprobung and beprobung.ergebnis == Beprobung.Ergebnis.POSITIV

    if abgelehnte.exists() or labor_positiv:
        gruende = []
        if abgelehnte.exists():
            gruende.append(
                "Ablehnung durch: "
                + ", ".join(str(z.landkreis) for z in abgelehnte)
            )
        if labor_positiv:
            gruende.append("Positives Laborergebnis (Erregernachweis).")
        antrag.status = Transportantrag.Status.ABGELEHNT
        antrag.abgelehnt_grund = " ".join(gruende)
        antrag.save(update_fields=["status", "abgelehnt_grund"])
        ereignis(antrag, f"Antrag abgelehnt. {antrag.abgelehnt_grund}")
        emails.sende_statusupdate_an_antragsteller(
            antrag,
            betreff="Ihr Transportantrag wurde abgelehnt",
            nachricht=antrag.abgelehnt_grund,
        )
        return

    # --- Genehmigungsfall -------------------------------------------------
    if antrag.alle_zustimmungen_erteilt() and antrag.labor_negativ():
        _genehmigung_erteilen(antrag)
        return

    # --- Sonst: weiter warten, Status sprechend setzen --------------------
    if not antrag.labor_negativ():
        antrag.status = Transportantrag.Status.WARTET_AUF_LABOR
    else:
        antrag.status = Transportantrag.Status.WARTET_AUF_ZUSTIMMUNG
    antrag.save(update_fields=["status"])


def _genehmigung_erteilen(antrag: Transportantrag):
    """Erstellt Genehmigung, PDF und Rechnung und setzt den Antrag auf genehmigt."""
    # Genehmigungsnummer fortlaufend vergeben.
    nummer = naechste_laufnummer("AG", Ausnahmegenehmigung.objects)
    genehmigung, _ = Ausnahmegenehmigung.objects.get_or_create(
        antrag=antrag, defaults={"genehmigungsnummer": nummer}
    )
    antrag.genehmigungsnummer = genehmigung.genehmigungsnummer
    antrag.status = Transportantrag.Status.GENEHMIGT
    antrag.save(update_fields=["genehmigungsnummer", "status"])

    # PDF pro Fahrzeug in einem Sammeldokument erzeugen und speichern.
    pdf_relpfad = erzeuge_genehmigungs_pdf(antrag, genehmigung)
    genehmigung.pdf.name = pdf_relpfad
    genehmigung.save(update_fields=["pdf"])

    ereignis(
        antrag,
        f"Ausnahmegenehmigung {genehmigung.genehmigungsnummer} automatisch erstellt "
        f"(PDF erzeugt).",
    )

    # Rechnung anlegen (Abrechnung über DB statt Excel).
    rechnung, neu = Rechnung.objects.get_or_create(
        antrag=antrag,
        defaults={
            "rechnungsnummer": naechste_laufnummer("RE", Rechnung.objects),
            "betrag": GEBUEHR_PRO_GENEHMIGUNG,
        },
    )
    if neu:
        ereignis(
            antrag,
            f"Rechnung {rechnung.rechnungsnummer} über {rechnung.betrag} EUR erstellt.",
        )

    # Antragsteller benachrichtigen, dass die Genehmigung druckbereit ist.
    emails.sende_statusupdate_an_antragsteller(
        antrag,
        betreff="Ihre Ausnahmegenehmigung ist druckbereit",
        nachricht=(
            f"Die Ausnahmegenehmigung {genehmigung.genehmigungsnummer} wurde erteilt. "
            f"Sie können das PDF im Portal abrufen."
        ),
    )
