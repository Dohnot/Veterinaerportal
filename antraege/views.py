"""
Views (HTTP-Schicht) des Veterinärportals.

Aufgabenteilung:
  * Views nehmen Requests entgegen, prüfen Rechte und rendern Templates.
  * Die eigentliche Geschäftslogik liegt in services.py (Workflow) – die Views
    rufen nur klar benannte Service-Funktionen auf.

Rollen:
  * Antragsteller   – normaler eingeloggter Nutzer; sieht/erfasst eigene Anträge.
  * Sachbearbeiter  – ``is_staff``-Nutzer; sieht alle Anträge, erfasst Laborergebnisse.
  * Behörde         – braucht KEIN Konto; entscheidet über tokenbasierten E-Mail-Link.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from . import services
from .forms import (
    FahrzeugFormSet,
    LaborergebnisForm,
    RegisterForm,
    TransportantragForm,
    ZustimmungEntscheidungForm,
)
from .models import Behoerdenzustimmung, Transportantrag


# ---------------------------------------------------------------------------
# Rollenprüfung
# ---------------------------------------------------------------------------
def ist_sachbearbeiter(user) -> bool:
    """Sachbearbeiter des Veterinäramts = Staff-Nutzer."""
    return user.is_authenticated and user.is_staff


# Decorator-Kurzform für Views, die nur Sachbearbeiter aufrufen dürfen.
sachbearbeiter_required = user_passes_test(ist_sachbearbeiter)


# ---------------------------------------------------------------------------
# Öffentliche / allgemeine Views
# ---------------------------------------------------------------------------
def home(request):
    """Startseite mit kurzer Erläuterung und Einstiegspunkten."""
    return render(request, "home.html")


def register(request):
    """Selbstregistrierung eines Antragstellers."""
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Konto erstellt. Bitte melden Sie sich an.")
            return redirect("login")
    else:
        form = RegisterForm()
    return render(request, "registration/register.html", {"form": form})


# ---------------------------------------------------------------------------
# Antragsteller-Bereich
# ---------------------------------------------------------------------------
@login_required
def antrag_neu(request):
    """Erfassung eines neuen Antrags inkl. mehrerer Fahrzeuge (Formset).

    Nach erfolgreichem Speichern wird der Workflow angestoßen
    (services.antrag_initialisieren): Ordner anlegen, Beprobung + Zustimmungen
    erzeugen, E-Mails an Behörden versenden.
    """
    if request.method == "POST":
        form = TransportantragForm(request.POST)
        formset = FahrzeugFormSet(request.POST)
        if form.is_valid() and formset.is_valid():
            # 1) Antragskopf speichern, Antragsteller serverseitig setzen.
            antrag = form.save(commit=False)
            antrag.antragsteller = request.user
            antrag.save()
            form.save_m2m()  # ManyToMany (durchfahrt_landkreise) speichern.

            # 2) Fahrzeuge des Formsets mit dem Antrag verknüpfen.
            formset.instance = antrag
            formset.save()

            # 3) Workflow anstoßen.
            services.antrag_initialisieren(antrag)

            messages.success(
                request,
                f"Antrag #{antrag.pk} eingereicht. Die beteiligten Behörden wurden "
                f"benachrichtigt.",
            )
            return redirect("antrag_detail", pk=antrag.pk)
    else:
        form = TransportantragForm()
        formset = FahrzeugFormSet()
    return render(request, "antrag_form.html", {"form": form, "formset": formset})


@login_required
def meine_antraege(request):
    """Liste der eigenen Anträge des angemeldeten Antragstellers."""
    antraege = Transportantrag.objects.filter(antragsteller=request.user)
    return render(
        request, "antrag_list.html", {"antraege": antraege, "titel": "Meine Anträge"}
    )


# ---------------------------------------------------------------------------
# Detailansicht (Antragsteller für eigene, Sachbearbeiter für alle)
# ---------------------------------------------------------------------------
@login_required
def antrag_detail(request, pk):
    antrag = get_object_or_404(Transportantrag, pk=pk)
    # Zugriffsschutz: Nur eigener Antrag oder Sachbearbeiter.
    if antrag.antragsteller_id != request.user.id and not ist_sachbearbeiter(request.user):
        messages.error(request, "Keine Berechtigung für diesen Antrag.")
        return redirect("meine_antraege")

    # Sachbearbeiter sehen zusätzlich das Laborergebnis-Formular.
    labor_form = None
    if ist_sachbearbeiter(request.user) and hasattr(antrag, "beprobung"):
        labor_form = LaborergebnisForm(instance=antrag.beprobung)

    return render(
        request,
        "antrag_detail.html",
        {
            "antrag": antrag,
            "labor_form": labor_form,
            "ist_sachbearbeiter": ist_sachbearbeiter(request.user),
        },
    )


@login_required
def antrag_pdf(request, pk):
    """Liefert das generierte Genehmigungs-PDF zum Download/Druck aus."""
    antrag = get_object_or_404(Transportantrag, pk=pk)
    if antrag.antragsteller_id != request.user.id and not ist_sachbearbeiter(request.user):
        raise Http404
    genehmigung = getattr(antrag, "ausnahmegenehmigung", None)
    if not genehmigung or not genehmigung.pdf:
        messages.error(request, "Für diesen Antrag liegt noch keine Genehmigung vor.")
        return redirect("antrag_detail", pk=pk)
    # FileResponse streamt die Datei effizient.
    return FileResponse(
        open(genehmigung.pdf.path, "rb"),
        content_type="application/pdf",
        filename=f"Genehmigung_{genehmigung.genehmigungsnummer}.pdf",
    )


# ---------------------------------------------------------------------------
# Sachbearbeiter-Bereich
# ---------------------------------------------------------------------------
@sachbearbeiter_required
def dashboard(request):
    """Zentrale Übersicht aller Vorgänge für das Veterinäramt.

    Optionaler Filter nach Status über ``?status=...``.
    """
    antraege = Transportantrag.objects.all()
    status_filter = request.GET.get("status")
    if status_filter:
        antraege = antraege.filter(status=status_filter)

    # Kennzahlen für die Kachel-Übersicht.
    kennzahlen = {
        "offen": Transportantrag.objects.exclude(
            status__in=[
                Transportantrag.Status.GENEHMIGT,
                Transportantrag.Status.ABGELEHNT,
            ]
        ).count(),
        "genehmigt": Transportantrag.objects.filter(
            status=Transportantrag.Status.GENEHMIGT
        ).count(),
        "abgelehnt": Transportantrag.objects.filter(
            status=Transportantrag.Status.ABGELEHNT
        ).count(),
    }
    return render(
        request,
        "dashboard.html",
        {
            "antraege": antraege,
            "kennzahlen": kennzahlen,
            "status_choices": Transportantrag.Status.choices,
            "aktiver_status": status_filter,
        },
    )


@sachbearbeiter_required
def laborergebnis_erfassen(request, pk):
    """Sachbearbeiter erfasst das Laborergebnis; danach prüft der Workflow,
    ob die Genehmigung erteilt werden kann."""
    antrag = get_object_or_404(Transportantrag, pk=pk)
    beprobung = getattr(antrag, "beprobung", None)
    if not beprobung:
        raise Http404("Keine Beprobung vorhanden.")

    if request.method == "POST":
        form = LaborergebnisForm(request.POST, instance=beprobung)
        if form.is_valid():
            form.save()
            # Workflow mit dem (ggf. neuen) Ergebnis informieren.
            services.laborergebnis_setzen(
                beprobung,
                ergebnis=beprobung.ergebnis,
                labor_name=beprobung.labor_name,
                akteur=request.user.get_username(),
            )
            messages.success(request, "Laborergebnis gespeichert.")
    return redirect("antrag_detail", pk=pk)


# ---------------------------------------------------------------------------
# Öffentliche Behörden-Entscheidung (tokenbasiert, KEIN Login nötig)
# ---------------------------------------------------------------------------
def zustimmung_entscheiden(request, token):
    """Seite, die eine Behörde über den E-Mail-Link aufruft.

    Sicherheit: Der Zugang erfolgt ausschließlich über das schwer erratbare
    Token (secrets.token_urlsafe). Ein bereits entschiedener Vorgang kann nicht
    erneut überschrieben werden (Schutz vor Doppelklicks / Replays).
    """
    zustimmung = get_object_or_404(Behoerdenzustimmung, token=token)

    # Bereits entschieden -> nur Anzeige, keine erneute Aktion.
    bereits_entschieden = zustimmung.status != Behoerdenzustimmung.Status.OFFEN

    if request.method == "POST" and not bereits_entschieden:
        form = ZustimmungEntscheidungForm(request.POST)
        if form.is_valid():
            kommentar = form.cleaned_data["kommentar"]
            # Welcher Button wurde gedrückt?
            zugestimmt = "zustimmen" in request.POST
            services.zustimmung_setzen(
                zustimmung,
                zugestimmt=zugestimmt,
                kommentar=kommentar,
                akteur=str(zustimmung.landkreis),
            )
            messages.success(
                request, "Vielen Dank. Ihre Entscheidung wurde gespeichert."
            )
            return redirect("zustimmung_entscheiden", token=token)
    else:
        form = ZustimmungEntscheidungForm()

    return render(
        request,
        "zustimmung_entscheiden.html",
        {
            "zustimmung": zustimmung,
            "antrag": zustimmung.antrag,
            "form": form,
            "bereits_entschieden": bereits_entschieden,
        },
    )
