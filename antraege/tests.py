"""
Automatisierte Tests für den Kern-Workflow des Veterinärportals.

Ausführen mit:  python manage.py test

Die Tests decken die fachlich kritischen Pfade ab:
  * Initialisierung erzeugt Beprobung + je Kreis eine Zustimmung.
  * Genehmigung entsteht NUR bei negativem Labor UND vollständiger Zustimmung.
  * Eine einzige Ablehnung führt zur Ablehnung des Vorgangs.
  * Ein positives Laborergebnis führt zur Ablehnung.
  * Eine gültige Generalgenehmigung ersetzt die Einzel-Zustimmung automatisch.
  * Der tokenbasierte Entscheidungs-Endpunkt funktioniert ohne Login.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from . import services
from .models import (
    Beprobung,
    Behoerdenzustimmung,
    Fahrzeug,
    Generalgenehmigung,
    Landkreis,
    Transportantrag,
)


class WorkflowTestBasis(TestCase):
    """Gemeinsame Testdaten: Nutzer, Landkreise, ein Standard-Antrag."""

    def setUp(self):
        self.user = User.objects.create_user("hof", email="hof@example.org", password="x")
        self.ol = Landkreis.objects.create(name="Stadt Oldenburg", email="ol@example.org")
        self.clp = Landkreis.objects.create(name="LK Cloppenburg", email="clp@example.org")
        self.amm = Landkreis.objects.create(
            name="LK Ammerland", email="amm@example.org", ist_quarantaenezone=True
        )

    def _antrag(self, **overrides):
        defaults = dict(
            antragsteller=self.user,
            betrieb_name="Hof",
            betrieb_adresse="Weg 1",
            betriebsnummer="DE123",
            verladeort_adresse="Start",
            verladeort_landkreis=self.ol,
            zieladresse="Ziel",
            ziel_landkreis=self.clp,
            tierart="Geflügel",
            anzahl=1000,
        )
        defaults.update(overrides)
        antrag = Transportantrag.objects.create(**defaults)
        Fahrzeug.objects.create(antrag=antrag, kennzeichen="OL-AA 1")
        return antrag


class InitialisierungTests(WorkflowTestBasis):
    def test_init_legt_beprobung_und_zustimmungen_an(self):
        antrag = self._antrag()
        antrag.durchfahrt_landkreise.add(self.amm)
        services.antrag_initialisieren(antrag)

        # Beprobung vorhanden, drei beteiligte Kreise -> drei Zustimmungen.
        self.assertTrue(hasattr(antrag, "beprobung"))
        self.assertEqual(antrag.zustimmungen.count(), 3)
        self.assertEqual(antrag.status, Transportantrag.Status.WARTET_AUF_LABOR)

    def test_doppelter_kreis_wird_entdoppelt(self):
        # Verladeort == Ziel -> nur eine Zustimmung.
        antrag = self._antrag(ziel_landkreis=self.ol)
        services.antrag_initialisieren(antrag)
        self.assertEqual(antrag.zustimmungen.count(), 1)


class GenehmigungTests(WorkflowTestBasis):
    def test_genehmigung_bei_negativ_und_allen_zustimmungen(self):
        antrag = self._antrag()
        services.antrag_initialisieren(antrag)
        for z in antrag.zustimmungen.all():
            services.zustimmung_setzen(z, zugestimmt=True)
        services.laborergebnis_setzen(antrag.beprobung, Beprobung.Ergebnis.NEGATIV)

        antrag.refresh_from_db()
        self.assertEqual(antrag.status, Transportantrag.Status.GENEHMIGT)
        self.assertTrue(antrag.genehmigungsnummer)
        # Genehmigung, PDF und Rechnung wurden erzeugt.
        self.assertTrue(antrag.ausnahmegenehmigung.pdf)
        self.assertTrue(hasattr(antrag, "rechnung"))

    def test_keine_genehmigung_ohne_labor(self):
        antrag = self._antrag()
        services.antrag_initialisieren(antrag)
        for z in antrag.zustimmungen.all():
            services.zustimmung_setzen(z, zugestimmt=True)
        antrag.refresh_from_db()
        # Alle stimmen zu, aber Labor fehlt -> noch nicht genehmigt.
        self.assertEqual(antrag.status, Transportantrag.Status.WARTET_AUF_LABOR)


class AblehnungTests(WorkflowTestBasis):
    def test_eine_ablehnung_lehnt_vorgang_ab(self):
        antrag = self._antrag()
        services.antrag_initialisieren(antrag)
        z = antrag.zustimmungen.first()
        services.zustimmung_setzen(z, zugestimmt=False, kommentar="Sperrzone")
        antrag.refresh_from_db()
        self.assertEqual(antrag.status, Transportantrag.Status.ABGELEHNT)

    def test_positives_labor_lehnt_ab(self):
        antrag = self._antrag()
        services.antrag_initialisieren(antrag)
        services.laborergebnis_setzen(antrag.beprobung, Beprobung.Ergebnis.POSITIV)
        antrag.refresh_from_db()
        self.assertEqual(antrag.status, Transportantrag.Status.ABGELEHNT)


class GeneralgenehmigungTests(WorkflowTestBasis):
    def test_generalgenehmigung_erteilt_zustimmung_automatisch(self):
        # Für Betrieb DE123 + Kreis Cloppenburg liegt eine Dauergenehmigung vor.
        Generalgenehmigung.objects.create(
            betriebsnummer="DE123",
            landkreis=self.clp,
            gueltig_bis=timezone.localdate() + timedelta(days=30),
        )
        antrag = self._antrag()
        services.antrag_initialisieren(antrag)
        z_clp = antrag.zustimmungen.get(landkreis=self.clp)
        self.assertEqual(z_clp.status, Behoerdenzustimmung.Status.ZUGESTIMMT)
        self.assertTrue(z_clp.per_generalgenehmigung)


class TokenEndpunktTests(WorkflowTestBasis):
    def test_behoerde_entscheidet_ueber_token_ohne_login(self):
        antrag = self._antrag()
        services.antrag_initialisieren(antrag)
        z = antrag.zustimmungen.first()
        # Öffentlicher Aufruf der Entscheidungsseite (kein Login).
        url = f"/zustimmung/{z.token}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        # Zustimmung per POST (Button "zustimmen").
        self.client.post(url, {"zustimmen": "1", "kommentar": "ok"})
        z.refresh_from_db()
        self.assertEqual(z.status, Behoerdenzustimmung.Status.ZUGESTIMMT)
