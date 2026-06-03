"""
Formulare des Veterinärportals.

Enthält:
  * RegisterForm        – Selbstregistrierung von Antragstellern (mit E-Mail).
  * TransportantragForm – Erfassung des Antrags (ohne die intern gesetzten Felder).
  * FahrzeugFormSet     – mehrere Fahrzeuge je Antrag (Inline-Formset).
  * LaborergebnisForm   – Erfassung des Laborergebnisses durch Sachbearbeiter.
  * ZustimmungEntscheidungForm – Kommentar bei der Behördenentscheidung.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Beprobung, Fahrzeug, Transportantrag


class RegisterForm(UserCreationForm):
    """Registrierung eines Antragstellers. E-Mail ist Pflicht, da darüber alle
    Statusbenachrichtigungen laufen."""

    email = forms.EmailField(required=True, label="E-Mail")

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class TransportantragForm(forms.ModelForm):
    """Antragsformular. Der Antragsteller, der Status und die Genehmigungsnummer
    werden NICHT vom Nutzer befüllt, sondern serverseitig gesetzt."""

    class Meta:
        model = Transportantrag
        fields = [
            "betrieb_name",
            "betrieb_adresse",
            "betriebsnummer",
            "verladeort_adresse",
            "verladeort_landkreis",
            "zieladresse",
            "ziel_landkreis",
            "durchfahrt_landkreise",
            "fahrtstrecke",
            "tierart",
            "anzahl",
            "grund",
        ]
        widgets = {
            "betrieb_adresse": forms.Textarea(attrs={"rows": 2}),
            "verladeort_adresse": forms.Textarea(attrs={"rows": 2}),
            "zieladresse": forms.Textarea(attrs={"rows": 2}),
            "fahrtstrecke": forms.Textarea(attrs={"rows": 2}),
            "grund": forms.Textarea(attrs={"rows": 2}),
            "durchfahrt_landkreise": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Einheitliche Bootstrap-Optik: allen Feldern (außer Checkboxen) die
        # Klasse "form-control" geben.
        for name, feld in self.fields.items():
            if name == "durchfahrt_landkreise":
                continue
            css = feld.widget.attrs.get("class", "")
            feld.widget.attrs["class"] = (css + " form-control").strip()


# Inline-Formset: erlaubt das Erfassen mehrerer Fahrzeuge innerhalb eines
# Antrags. extra=1 zeigt initial eine leere Zeile; per JS/Button erweiterbar.
FahrzeugFormSet = forms.inlineformset_factory(
    Transportantrag,
    Fahrzeug,
    fields=["kennzeichen", "fahrzeugtyp", "fahrer_name"],
    extra=1,
    can_delete=True,
    widgets={
        "kennzeichen": forms.TextInput(attrs={"class": "form-control"}),
        "fahrzeugtyp": forms.TextInput(attrs={"class": "form-control"}),
        "fahrer_name": forms.TextInput(attrs={"class": "form-control"}),
    },
)


class LaborergebnisForm(forms.ModelForm):
    """Erfassung des Laborergebnisses durch das Veterinäramt."""

    class Meta:
        model = Beprobung
        fields = ["labor_name", "probedatum", "ergebnis", "bemerkung"]
        widgets = {
            "probedatum": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "labor_name": forms.TextInput(attrs={"class": "form-control"}),
            "ergebnis": forms.Select(attrs={"class": "form-control"}),
            "bemerkung": forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
        }


class ZustimmungEntscheidungForm(forms.Form):
    """Formular auf der öffentlichen Entscheidungsseite (E-Mail-Link).

    Die eigentliche Entscheidung (zustimmen/ablehnen) wird über den geklickten
    Submit-Button transportiert; hier optional ein Kommentar der Behörde."""

    kommentar = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
        label="Kommentar (optional)",
    )
