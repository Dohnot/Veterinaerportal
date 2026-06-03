"""
Management-Kommando: ``python manage.py demo_daten``

Legt Beispiel-Stammdaten an, damit das Portal sofort ausprobiert werden kann:
  * mehrere Landkreise (inkl. einer Quarantänezone),
  * einen Demo-Antragsteller,
  * optional einen Beispiel-Sachbearbeiter (Staff).

Das Kommando ist idempotent: mehrfaches Ausführen erzeugt keine Dubletten.
"""

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from antraege.models import Landkreis


class Command(BaseCommand):
    help = "Legt Demo-Stammdaten (Landkreise, Demo-Nutzer) an."

    def handle(self, *args, **options):
        # --- Landkreise -----------------------------------------------------
        landkreise = [
            ("Stadt Oldenburg", "oldenburg@example.org", False),
            ("Landkreis Cloppenburg", "cloppenburg@example.org", False),
            ("Landkreis Oldenburg", "lk-oldenburg@example.org", False),
            ("Landkreis Ammerland", "ammerland@example.org", True),  # Quarantäne
            ("Landkreis Vechta", "vechta@example.org", False),
        ]
        for name, email, quarantaene in landkreise:
            obj, neu = Landkreis.objects.get_or_create(
                name=name,
                defaults={"email": email, "ist_quarantaenezone": quarantaene},
            )
            self.stdout.write(
                ("angelegt:  " if neu else "vorhanden: ") + str(obj)
            )

        # --- Demo-Antragsteller --------------------------------------------
        if not User.objects.filter(username="antragsteller").exists():
            User.objects.create_user(
                "antragsteller",
                email="antragsteller@example.org",
                password="demo12345",
            )
            self.stdout.write(
                self.style.SUCCESS("Demo-Antragsteller angelegt: antragsteller / demo12345")
            )

        # --- Demo-Sachbearbeiter (Staff) -----------------------------------
        if not User.objects.filter(username="sachbearbeiter").exists():
            u = User.objects.create_user(
                "sachbearbeiter",
                email="sachbearbeiter@example.org",
                password="demo12345",
            )
            u.is_staff = True  # darf Dashboard sehen und Laborergebnisse erfassen
            u.save()
            self.stdout.write(
                self.style.SUCCESS("Demo-Sachbearbeiter angelegt: sachbearbeiter / demo12345")
            )

        self.stdout.write(self.style.SUCCESS("Demo-Daten bereit."))
