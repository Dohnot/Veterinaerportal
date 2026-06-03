"""
Django-Admin-Konfiguration.

Das Admin dient dem Veterinäramt als mächtiges Backoffice:
  * Stammdaten pflegen (Landkreise, Generalgenehmigungen).
  * Vorgänge inkl. Fahrzeugen, Beprobung, Zustimmungen, Rechnung im Überblick.
  * Audit-Log (Vorgangsereignisse) revisionssicher einsehen.

Wichtig: Statusänderungen mit fachlicher Wirkung laufen idealerweise über die
Portal-Views/Services. Das Admin ist für Stammdaten und Korrekturen gedacht.
"""

from django.contrib import admin

from .models import (
    Ausnahmegenehmigung,
    Beprobung,
    Behoerdenzustimmung,
    Fahrzeug,
    Generalgenehmigung,
    Landkreis,
    Rechnung,
    Transportantrag,
    Vorgangsereignis,
)


# ---------------------------------------------------------------------------
# Inlines: zeigen abhängige Datensätze direkt in der Antrags-Detailseite.
# ---------------------------------------------------------------------------
class FahrzeugInline(admin.TabularInline):
    model = Fahrzeug
    extra = 0


class BeprobungInline(admin.StackedInline):
    model = Beprobung
    extra = 0
    can_delete = False


class ZustimmungInline(admin.TabularInline):
    model = Behoerdenzustimmung
    extra = 0
    # Token/Entscheidungszeitpunkt sind systemseitig und nur lesbar.
    readonly_fields = ("token", "versendet_am", "entschieden_am", "per_generalgenehmigung")


class EreignisInline(admin.TabularInline):
    model = Vorgangsereignis
    extra = 0
    readonly_fields = ("zeitpunkt", "akteur", "beschreibung")
    ordering = ("-zeitpunkt",)

    def has_add_permission(self, request, obj=None):
        # Audit-Log darf im Admin nicht manuell ergänzt werden.
        return False


@admin.register(Transportantrag)
class TransportantragAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "betrieb_name",
        "tierart",
        "anzahl",
        "verladeort_landkreis",
        "ziel_landkreis",
        "status",
        "genehmigungsnummer",
        "erstellt_am",
    )
    list_filter = ("status", "tierart", "verladeort_landkreis", "ziel_landkreis")
    search_fields = (
        "betrieb_name",
        "betriebsnummer",
        "genehmigungsnummer",
        "antragsteller__username",
    )
    date_hierarchy = "erstellt_am"
    readonly_fields = ("genehmigungsnummer", "erstellt_am", "geaendert_am")
    inlines = [FahrzeugInline, BeprobungInline, ZustimmungInline, EreignisInline]
    filter_horizontal = ("durchfahrt_landkreise",)


@admin.register(Landkreis)
class LandkreisAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "ist_quarantaenezone", "aktiv")
    list_filter = ("ist_quarantaenezone", "aktiv")
    list_editable = ("ist_quarantaenezone", "aktiv")
    search_fields = ("name", "email")


@admin.register(Generalgenehmigung)
class GeneralgenehmigungAdmin(admin.ModelAdmin):
    list_display = ("betriebsnummer", "landkreis", "aktenzeichen", "gueltig_bis")
    list_filter = ("landkreis",)
    search_fields = ("betriebsnummer", "aktenzeichen")


@admin.register(Behoerdenzustimmung)
class BehoerdenzustimmungAdmin(admin.ModelAdmin):
    list_display = ("antrag", "landkreis", "rolle", "status", "entschieden_am")
    list_filter = ("status", "rolle", "landkreis")
    search_fields = ("antrag__id", "landkreis__name")
    readonly_fields = ("token",)


@admin.register(Ausnahmegenehmigung)
class AusnahmegenehmigungAdmin(admin.ModelAdmin):
    list_display = ("genehmigungsnummer", "antrag", "erstellt_am", "gueltig_bis")
    search_fields = ("genehmigungsnummer",)


@admin.register(Rechnung)
class RechnungAdmin(admin.ModelAdmin):
    list_display = ("rechnungsnummer", "antrag", "betrag", "bezahlt", "erstellt_am")
    list_filter = ("bezahlt",)
    list_editable = ("bezahlt",)
    search_fields = ("rechnungsnummer",)


@admin.register(Vorgangsereignis)
class VorgangsereignisAdmin(admin.ModelAdmin):
    list_display = ("zeitpunkt", "antrag", "akteur", "beschreibung")
    list_filter = ("akteur",)
    search_fields = ("antrag__id", "beschreibung")
    readonly_fields = ("antrag", "zeitpunkt", "akteur", "beschreibung")
