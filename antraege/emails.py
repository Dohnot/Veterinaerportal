"""
E-Mail-Funktionen des Portals.

Alle ausgehenden Benachrichtigungen sind hier gebündelt. In der Entwicklung
landen die Mails dank Konsolen-Backend (siehe settings.py) einfach im Log,
sodass man die Genehmigungslinks bequem kopieren kann. In Produktion genügt
das Setzen der EMAIL_HOST-Umgebungsvariablen für echten SMTP-Versand.
"""

import logging

from django.core.mail import send_mail

logger = logging.getLogger("antraege")


def sende_zustimmungsanfrage(zustimmung):
    """Sendet einer Behörde die Anfrage mit dem Entscheidungslink.

    Der Link führt auf eine Seite, auf der die Behörde OHNE Login zustimmen
    oder ablehnen kann – das Token im Link identifiziert den Vorgang.
    """
    antrag = zustimmung.antrag
    url = zustimmung.entscheidungs_url()
    betreff = f"[Veterinärportal] Zustimmung erforderlich – Antrag #{antrag.pk}"
    nachricht = (
        f"Sehr geehrte Damen und Herren des {zustimmung.landkreis.name},\n\n"
        f"für den folgenden Tiertransport ist Ihre Zustimmung erforderlich "
        f"(Ihre Rolle: {zustimmung.get_rolle_display()}):\n\n"
        f"  Antrag:        #{antrag.pk}\n"
        f"  Betrieb:       {antrag.betrieb_name} (Betriebsnr. {antrag.betriebsnummer})\n"
        f"  Tierart/Anzahl:{antrag.tierart} / {antrag.anzahl}\n"
        f"  Verladeort:    {antrag.verladeort_adresse} ({antrag.verladeort_landkreis})\n"
        f"  Ziel:          {antrag.zieladresse} ({antrag.ziel_landkreis})\n\n"
        f"Bitte treffen Sie Ihre Entscheidung über folgenden Link:\n"
        f"  {url}\n\n"
        f"Mit freundlichen Grüßen\n"
        f"Veterinärportal (automatische Nachricht)"
    )
    _versenden(betreff, nachricht, [zustimmung.landkreis.email])


def sende_statusupdate_an_antragsteller(antrag, betreff: str, nachricht: str):
    """Informiert den Antragsteller über Statusänderungen seines Vorgangs."""
    empfaenger = getattr(antrag.antragsteller, "email", "")
    if not empfaenger:
        logger.warning(
            "Antrag #%s: Antragsteller hat keine E-Mail – Update nicht versendet.",
            antrag.pk,
        )
        return
    voller_betreff = f"[Veterinärportal] Antrag #{antrag.pk}: {betreff}"
    voller_text = (
        f"Hallo {antrag.antragsteller.get_username()},\n\n"
        f"{nachricht}\n\n"
        f"Aktueller Status: {antrag.get_status_display()}\n\n"
        f"Mit freundlichen Grüßen\nVeterinärportal"
    )
    _versenden(voller_betreff, voller_text, [empfaenger])


def _versenden(betreff: str, nachricht: str, empfaenger: list[str]):
    """Kapselt send_mail mit Fehler-Logging, damit der Workflow nicht abbricht,
    falls der Mailserver temporär nicht erreichbar ist."""
    try:
        send_mail(betreff, nachricht, None, empfaenger, fail_silently=False)
        logger.info("E-Mail versendet an %s: %s", empfaenger, betreff)
    except Exception as exc:  # pragma: no cover - reine Robustheit
        logger.error("E-Mail-Versand an %s fehlgeschlagen: %s", empfaenger, exc)
