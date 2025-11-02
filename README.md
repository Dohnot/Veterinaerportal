# Veterinärportal (MVP)

## Schnellstart (lokal)
1. Python 3.10+ empfehlen.
2. Virtuelle Umgebung erstellen und aktivieren:
   ```bash
   python -m venv .venv
   source .venv/bin/activate   # Linux/macOS
   .venv\Scripts\activate    # Windows (PowerShell)
   ```
3. Abhängigkeiten installieren:
   ```bash
   pip install -r requirements.txt
   ```
4. Migrationen anlegen und DB erstellen:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```
5. Superuser anlegen (Veterinäramt-Mitarbeiter):
   ```bash
   python manage.py createsuperuser
   ```
6. Server starten:
   ```bash
   python manage.py runserver
   ```
7. Seiten:
   - `/` : Startseite
   - `/register/` : Benutzerregistrierung (Antragsteller)
   - `/login/` : Login
   - `/antrag-neu/` : Antrag einreichen (eingeloggt)
   - `/meine-antraege/` : Eigene Anträge
   - `/admin/` : Django Admin (Mitarbeiter können hier Staff-Accounts verwalten)

## Hinweise / nächste Schritte
- PDF-Erstellung nutzt `reportlab` (einfaches Beispiel).
- Für Produktionsbetrieb: SECRET_KEY, DEBUG, ALLOWED_HOSTS, HTTPS, Berechtigungen anpassen.
- Später: Word-Vorlagen mit python-docx, erweitertes Template-Management, Rollen-Feinsteuerung, Audit-Log.
