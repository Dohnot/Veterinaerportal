"""
Datenmodell des Veterinärportals.

Fachlicher Hintergrund (Krisenfall, z. B. Geflügelpest):
Schlachtgeflügel darf in Krisenzeiten nur nach vorheriger Beprobung und mit
Genehmigung ALLER beteiligten Behörden transportiert werden. Ein Vorgang
durchläuft daher mehrere Stufen:

    Antrag  ->  Beprobung (Labor)        \
            ->  Zustimmungen der Landkreise  >  Ausnahmegenehmigung  ->  Rechnung
                (Verladeort, Ziel, Durchfahrt) /

Die wichtigsten Entitäten:
    * Landkreis            – beteiligte Behörde, ggf. Quarantänezone
    * Transportantrag      – der eigentliche Vorgang (Kopf)
    * Fahrzeug             – n Fahrzeuge je Antrag (eigene Genehmigung/PDF je Kfz)
    * Beprobung            – Probenahme + Laborergebnis
    * Behoerdenzustimmung  – je beteiligtem Landkreis eine Zustimmung (per E-Mail-Link)
    * Ausnahmegenehmigung  – wird automatisch erstellt, wenn alle Bedingungen erfüllt
    * Rechnung             – Abrechnung der erteilten Genehmigung
    * Vorgangsereignis     – Audit-Log für lückenlose Nachvollziehbarkeit
"""

import secrets

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


# ===========================================================================
#  Stammdaten: Landkreis / beteiligte Behörde
# ===========================================================================
class Landkreis(models.Model):
    """Ein Landkreis bzw. eine beteiligte Veterinärbehörde.

    Über das Flag ``ist_quarantaenezone`` lässt sich steuern, ob ein Kreis
    aktuell als Sperr-/Quarantänezone gilt. Liegt der Verladeort in einer
    solchen Zone oder führt die Strecke hindurch, ist die Zustimmung dieses
    Kreises zwingend erforderlich.
    """

    name = models.CharField("Name", max_length=120, unique=True)
    # E-Mail, an die der Genehmigungslink versendet wird.
    email = models.EmailField("E-Mail der Behörde")
    ist_quarantaenezone = models.BooleanField(
        "Aktuell Quarantänezone",
        default=False,
        help_text="Aktivieren, wenn dieser Kreis derzeit als Sperrzone gilt.",
    )
    aktiv = models.BooleanField("Aktiv", default=True)

    class Meta:
        verbose_name = "Landkreis / Behörde"
        verbose_name_plural = "Landkreise / Behörden"
        ordering = ["name"]

    def __str__(self):
        markierung = " ⚠ Quarantäne" if self.ist_quarantaenezone else ""
        return f"{self.name}{markierung}"


# ===========================================================================
#  Generalgenehmigung (Erkennung vorhandener Dauergenehmigungen)
# ===========================================================================
class Generalgenehmigung(models.Model):
    """Eine bereits erteilte Dauer-/Generalgenehmigung.

    Existiert für eine Kombination aus Betriebsnummer und Landkreis eine
    gültige Generalgenehmigung, kann der Workflow die Einzel-Zustimmung dieses
    Kreises automatisch als erteilt betrachten (Automatisierungsansatz
    "Erkennung vorhandener Generalgenehmigungen").
    """

    betriebsnummer = models.CharField("Betriebsnummer", max_length=50)
    landkreis = models.ForeignKey(
        Landkreis, on_delete=models.CASCADE, related_name="generalgenehmigungen"
    )
    aktenzeichen = models.CharField("Aktenzeichen", max_length=80, blank=True)
    gueltig_bis = models.DateField("Gültig bis")
    bemerkung = models.TextField("Bemerkung", blank=True)

    class Meta:
        verbose_name = "Generalgenehmigung"
        verbose_name_plural = "Generalgenehmigungen"
        ordering = ["-gueltig_bis"]

    def __str__(self):
        return f"Generalgenehmigung {self.betriebsnummer} / {self.landkreis}"

    def ist_gueltig(self) -> bool:
        return self.gueltig_bis >= timezone.localdate()


# ===========================================================================
#  Transportantrag – der Vorgangskopf
# ===========================================================================
class Transportantrag(models.Model):
    """Der zentrale Vorgang: ein Antrag auf Beprobung und Tiertransport."""

    # ---- Statusmaschine ---------------------------------------------------
    # Der Status spiegelt die Position im Workflow wider. Übergänge werden in
    # antraege/services.py gesteuert (nicht wild in den Views).
    class Status(models.TextChoices):
        EINGEGANGEN = "eingegangen", "Eingegangen"
        IN_PRUEFUNG = "in_pruefung", "In Prüfung"
        WARTET_AUF_ZUSTIMMUNG = "wartet_zustimmung", "Wartet auf Zustimmungen"
        WARTET_AUF_LABOR = "wartet_labor", "Wartet auf Laborergebnis"
        GENEHMIGT = "genehmigt", "Genehmigt"
        ABGELEHNT = "abgelehnt", "Abgelehnt"

    # ---- Antragsteller / Betrieb -----------------------------------------
    antragsteller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="antraege",
        verbose_name="Antragsteller (Portal-Konto)",
    )
    betrieb_name = models.CharField("Name / Betrieb", max_length=200)
    betrieb_adresse = models.TextField("Adresse des Betriebs")
    betriebsnummer = models.CharField("Betriebsnummer", max_length=50)

    # ---- Transportdaten ---------------------------------------------------
    verladeort_adresse = models.TextField("Verladeort (Adresse)")
    verladeort_landkreis = models.ForeignKey(
        Landkreis,
        on_delete=models.PROTECT,
        related_name="antraege_verladeort",
        verbose_name="Landkreis des Verladeorts",
    )
    zieladresse = models.TextField("Zieladresse (z. B. Schlachthof)")
    ziel_landkreis = models.ForeignKey(
        Landkreis,
        on_delete=models.PROTECT,
        related_name="antraege_ziel",
        verbose_name="Landkreis des Ziels",
    )
    # Landkreise, durch die der Transport zusätzlich hindurchführt. Alle hier
    # genannten Kreise müssen ebenfalls zustimmen.
    durchfahrt_landkreise = models.ManyToManyField(
        Landkreis,
        blank=True,
        related_name="antraege_durchfahrt",
        verbose_name="Durchfahrene Landkreise",
    )
    fahrtstrecke = models.TextField(
        "Beschreibung der Fahrtstrecke",
        blank=True,
        help_text="Optionale Freitext-/Routenbeschreibung.",
    )

    # ---- Tierdaten --------------------------------------------------------
    tierart = models.CharField("Tierart", max_length=100, default="Schlachtgeflügel")
    anzahl = models.PositiveIntegerField("Anzahl der Tiere")
    grund = models.TextField("Begründung / Bemerkungen", blank=True)

    # ---- Verwaltung -------------------------------------------------------
    status = models.CharField(
        "Status", max_length=30, choices=Status.choices, default=Status.EINGEGANGEN
    )
    genehmigungsnummer = models.CharField(
        "Genehmigungsnummer", max_length=40, blank=True, db_index=True
    )
    erstellt_am = models.DateTimeField("Erstellt am", auto_now_add=True)
    geaendert_am = models.DateTimeField("Geändert am", auto_now=True)
    abgelehnt_grund = models.TextField("Ablehnungsgrund", blank=True)

    class Meta:
        verbose_name = "Transportantrag"
        verbose_name_plural = "Transportanträge"
        ordering = ["-erstellt_am"]

    def __str__(self):
        return f"Antrag #{self.pk} – {self.betrieb_name} ({self.get_status_display()})"

    def get_absolute_url(self):
        return reverse("antrag_detail", args=[self.pk])

    # ---- Abgeleitete Eigenschaften ---------------------------------------
    def beteiligte_landkreise(self):
        """Alle Landkreise, deren Zustimmung der Vorgang berührt.

        Das sind Verladeort, Ziel sowie alle durchfahrenen Kreise. Über ein
        ``set`` entfernen wir Dubletten (z. B. wenn Verlade- und Ziel-Kreis
        identisch sind).
        """
        kreise = {self.verladeort_landkreis_id, self.ziel_landkreis_id}
        kreise.update(self.durchfahrt_landkreise.values_list("id", flat=True))
        kreise.discard(None)
        return Landkreis.objects.filter(id__in=kreise)

    @property
    def ist_abgeschlossen(self) -> bool:
        return self.status in (self.Status.GENEHMIGT, self.Status.ABGELEHNT)

    def alle_zustimmungen_erteilt(self) -> bool:
        """True, wenn mindestens eine Zustimmung existiert und alle erteilt sind."""
        zustimmungen = self.zustimmungen.all()
        return bool(zustimmungen) and all(
            z.status == Behoerdenzustimmung.Status.ZUGESTIMMT for z in zustimmungen
        )

    def labor_negativ(self) -> bool:
        """True, wenn ein negatives (= unbedenkliches) Laborergebnis vorliegt."""
        beprobung = getattr(self, "beprobung", None)
        return bool(beprobung) and beprobung.ergebnis == Beprobung.Ergebnis.NEGATIV


# ===========================================================================
#  Fahrzeug – je Antrag können mehrere Fahrzeuge erfasst werden
# ===========================================================================
class Fahrzeug(models.Model):
    """Ein Transportfahrzeug. Pro Fahrzeug wird eine eigene Genehmigung/ein
    eigenes PDF erzeugt (Anforderung: "druckbare Genehmigung pro Fahrzeug")."""

    antrag = models.ForeignKey(
        Transportantrag, on_delete=models.CASCADE, related_name="fahrzeuge"
    )
    kennzeichen = models.CharField("Amtliches Kennzeichen", max_length=20)
    fahrzeugtyp = models.CharField("Fahrzeugtyp", max_length=100, blank=True)
    fahrer_name = models.CharField("Fahrer (optional)", max_length=120, blank=True)

    class Meta:
        verbose_name = "Fahrzeug"
        verbose_name_plural = "Fahrzeuge"
        ordering = ["id"]

    def __str__(self):
        return self.kennzeichen


# ===========================================================================
#  Beprobung – Probenahme und Laborergebnis
# ===========================================================================
class Beprobung(models.Model):
    """Dokumentiert die Beprobung der Tiere und das Laborergebnis.

    Pro Antrag genau eine Beprobung (OneToOne). Erst ein NEGATIVES Ergebnis
    (= kein Erregernachweis) erlaubt zusammen mit allen Zustimmungen die
    Erteilung der Ausnahmegenehmigung.
    """

    class Status(models.TextChoices):
        OFFEN = "offen", "Probenahme offen"
        AN_LABOR_GESENDET = "an_labor", "An Labor gesendet"
        ERGEBNIS_VORHANDEN = "ergebnis", "Ergebnis vorhanden"

    class Ergebnis(models.TextChoices):
        AUSSTEHEND = "ausstehend", "Ausstehend"
        NEGATIV = "negativ", "Negativ (unbedenklich)"
        POSITIV = "positiv", "Positiv (Erregernachweis)"

    antrag = models.OneToOneField(
        Transportantrag, on_delete=models.CASCADE, related_name="beprobung"
    )
    status = models.CharField(
        "Status", max_length=20, choices=Status.choices, default=Status.OFFEN
    )
    labor_name = models.CharField("Labor", max_length=150, blank=True)
    probedatum = models.DateField("Datum der Probenahme", null=True, blank=True)
    ergebnis = models.CharField(
        "Laborergebnis",
        max_length=20,
        choices=Ergebnis.choices,
        default=Ergebnis.AUSSTEHEND,
    )
    ergebnisdatum = models.DateField("Datum des Ergebnisses", null=True, blank=True)
    bemerkung = models.TextField("Bemerkung", blank=True)

    class Meta:
        verbose_name = "Beprobung"
        verbose_name_plural = "Beprobungen"

    def __str__(self):
        return f"Beprobung zu Antrag #{self.antrag_id} – {self.get_ergebnis_display()}"


# ===========================================================================
#  Behoerdenzustimmung – je beteiligtem Landkreis eine Zustimmung
# ===========================================================================
class Behoerdenzustimmung(models.Model):
    """Die Zustimmung eines einzelnen Landkreises zu einem Transport.

    Kernidee der Anforderung: Die Behörde erhält eine E-Mail mit einem
    eindeutigen Link. Über diesen Link kann sie OHNE Login direkt zustimmen
    oder ablehnen; dabei wird der Status hier in der Datenbank geändert.
    Der Link enthält ein kryptografisch sicheres, schwer erratbares ``token``.
    """

    class Rolle(models.TextChoices):
        VERLADEORT = "verladeort", "Verladeort"
        ZIEL = "ziel", "Zielort"
        DURCHFAHRT = "durchfahrt", "Durchfahrt"

    class Status(models.TextChoices):
        OFFEN = "offen", "Offen"
        ZUGESTIMMT = "zugestimmt", "Zugestimmt"
        ABGELEHNT = "abgelehnt", "Abgelehnt"

    antrag = models.ForeignKey(
        Transportantrag, on_delete=models.CASCADE, related_name="zustimmungen"
    )
    landkreis = models.ForeignKey(
        Landkreis, on_delete=models.PROTECT, related_name="zustimmungen"
    )
    rolle = models.CharField("Rolle", max_length=20, choices=Rolle.choices)
    status = models.CharField(
        "Status", max_length=20, choices=Status.choices, default=Status.OFFEN
    )
    # Eindeutiges Token für den E-Mail-Link. URL-sicherer Zufall.
    token = models.CharField("Zugriffstoken", max_length=64, unique=True, db_index=True)
    kommentar = models.TextField("Kommentar der Behörde", blank=True)
    per_generalgenehmigung = models.BooleanField(
        "Automatisch via Generalgenehmigung", default=False
    )
    versendet_am = models.DateTimeField("E-Mail versendet am", null=True, blank=True)
    entschieden_am = models.DateTimeField("Entschieden am", null=True, blank=True)

    class Meta:
        verbose_name = "Behördenzustimmung"
        verbose_name_plural = "Behördenzustimmungen"
        # Ein Landkreis stimmt je Antrag nur einmal ab.
        unique_together = ("antrag", "landkreis")
        ordering = ["id"]

    def __str__(self):
        return f"{self.landkreis} – {self.get_status_display()} (Antrag #{self.antrag_id})"

    @staticmethod
    def neues_token() -> str:
        """Erzeugt ein kryptografisch sicheres, URL-taugliches Token."""
        return secrets.token_urlsafe(32)

    def save(self, *args, **kwargs):
        # Beim ersten Speichern automatisch ein Token vergeben.
        if not self.token:
            self.token = self.neues_token()
        super().save(*args, **kwargs)

    def entscheidungs_url(self) -> str:
        """Absolute URL für den E-Mail-Link (Übersicht mit Zustimmen/Ablehnen)."""
        pfad = reverse("zustimmung_entscheiden", args=[self.token])
        return f"{settings.PORTAL_BASE_URL}{pfad}"


# ===========================================================================
#  Ausnahmegenehmigung – das finale, druckbare Dokument
# ===========================================================================
class Ausnahmegenehmigung(models.Model):
    """Die erteilte Ausnahmegenehmigung. Wird automatisch erstellt, sobald
    Laborergebnis negativ ist UND alle Zustimmungen vorliegen."""

    antrag = models.OneToOneField(
        Transportantrag, on_delete=models.CASCADE, related_name="ausnahmegenehmigung"
    )
    genehmigungsnummer = models.CharField("Genehmigungsnummer", max_length=40, unique=True)
    erstellt_am = models.DateTimeField("Erstellt am", auto_now_add=True)
    gueltig_von = models.DateField("Gültig von", default=timezone.localdate)
    gueltig_bis = models.DateField("Gültig bis", null=True, blank=True)
    # Pfad zum erzeugten Sammel-PDF (relativ zu MEDIA_ROOT).
    pdf = models.FileField("Genehmigungs-PDF", upload_to="genehmigungen/", blank=True)

    class Meta:
        verbose_name = "Ausnahmegenehmigung"
        verbose_name_plural = "Ausnahmegenehmigungen"

    def __str__(self):
        return f"Genehmigung {self.genehmigungsnummer}"


# ===========================================================================
#  Rechnung – Abrechnung der erteilten Genehmigung
# ===========================================================================
class Rechnung(models.Model):
    """Einfache Abrechnung. Wird mit Erteilung der Genehmigung angelegt und
    löst die Anforderung "Abrechnungsdaten über Datenbank statt Excel"."""

    antrag = models.OneToOneField(
        Transportantrag, on_delete=models.CASCADE, related_name="rechnung"
    )
    rechnungsnummer = models.CharField("Rechnungsnummer", max_length=40, unique=True)
    betrag = models.DecimalField("Betrag (EUR)", max_digits=10, decimal_places=2)
    erstellt_am = models.DateTimeField("Erstellt am", auto_now_add=True)
    bezahlt = models.BooleanField("Bezahlt", default=False)

    class Meta:
        verbose_name = "Rechnung"
        verbose_name_plural = "Rechnungen"

    def __str__(self):
        return f"Rechnung {self.rechnungsnummer} – {self.betrag} EUR"


# ===========================================================================
#  Vorgangsereignis – Audit-Log für lückenlose Nachvollziehbarkeit
# ===========================================================================
class Vorgangsereignis(models.Model):
    """Protokolliert jede relevante Aktion an einem Antrag (wer/was/wann).

    Behörden müssen Entscheidungen revisionssicher nachvollziehen können –
    deshalb schreibt der Workflow hier für jeden Schritt einen Eintrag.
    """

    antrag = models.ForeignKey(
        Transportantrag, on_delete=models.CASCADE, related_name="ereignisse"
    )
    zeitpunkt = models.DateTimeField("Zeitpunkt", auto_now_add=True)
    akteur = models.CharField("Akteur", max_length=150, blank=True)
    beschreibung = models.TextField("Beschreibung")

    class Meta:
        verbose_name = "Vorgangsereignis"
        verbose_name_plural = "Vorgangsereignisse"
        ordering = ["-zeitpunkt"]

    def __str__(self):
        return f"[{self.zeitpunkt:%d.%m.%Y %H:%M}] {self.beschreibung[:60]}"
