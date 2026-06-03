# Veterinärportal – Tiertransport-Ausnahmegenehmigungen

Webportal für eine Veterinärbehörde zur Beantragung, Koordination und
Genehmigung von Schlachtgeflügel-Transporten im Krisenfall (z. B. Geflügelpest).

Das Portal bildet den vollständigen Behörden-Workflow ab:

```
Antrag  ─►  Beprobung (Labor)            ─┐
        ─►  Zustimmung aller Landkreise   ├─►  Ausnahmegenehmigung (PDF)  ─►  Rechnung
            (Verladeort · Ziel · Durchfahrt)┘     (automatisch bei Erfüllung)
```

---

## 1. Funktionsumfang

**Antragsteller (Webportal)**
- Registrierung / Login
- Antrag erfassen: Betrieb (Name, Adresse, Betriebsnummer), Verladeort, Ziel,
  durchfahrene Landkreise, Tierart/Anzahl, **mehrere Fahrzeuge** je Antrag
- eigene Anträge einsehen, Status verfolgen, Genehmigungs-PDF abrufen

**Behörde (ohne Konto, per E-Mail-Link)**
- erhält automatisch eine E-Mail mit einem **tokenbasierten Entscheidungslink**
- stimmt direkt zu oder lehnt ab – der Status wird in der Datenbank gesetzt

**Sachbearbeiter / Veterinäramt (`is_staff`)**
- zentrales **Dashboard** mit Kennzahlen und Statusfilter über alle Vorgänge
- Laborergebnis erfassen
- vollständiges Django-Admin (Stammdaten, Vorgänge, Rechnungen, Audit-Log)

**Automatisierungen (in `antraege/services.py`)**
- automatisches Anlegen einer Ordnerstruktur je Vorgang
- Ermittlung aller beteiligten Landkreise (Verladeort, Ziel, Durchfahrt)
- Erkennung gültiger **Generalgenehmigungen** → Zustimmung automatisch
- automatischer Mailversand an die Behörden
- **automatische Erstellung der Ausnahmegenehmigung**, sobald Laborergebnis
  negativ ist **und** alle Zustimmungen vorliegen
- PDF-Erstellung **pro Fahrzeug**, automatische Genehmigungs-/Rechnungsnummern
- Benachrichtigung des Antragstellers bei jeder Statusänderung
- revisionssicheres **Audit-Log** (jede Aktion mit Zeit, Akteur, Beschreibung)

---

## 2. Architektur – Bewertung & Begründung

Die vorgeschlagene Architektur ist **sehr gut geeignet** und wurde übernommen:

| Baustein | Einsatz | Bewertung |
|----------|---------|-----------|
| **Python / Django** | Anwendung, ORM, Admin, Auth | ✅ ideal für ein formular-/workflowlastiges Behördenportal; Admin spart enorm Aufwand |
| **PostgreSQL** | Datenbank | ✅ robust, transaktionssicher – passend für Verwaltungsdaten |
| **Gunicorn** | WSGI-App-Server | ✅ Standard für Django in Produktion |
| **nginx** | Reverse-Proxy, Static/Media | ✅ liefert statische Dateien/PDFs aus, TLS-Terminierung |
| **GitHub** | Entwicklung/CI | ✅ |
| **Docker** | Deployment | ✅ sinnvoll – komplettes Setup (db + web + nginx) reproduzierbar |

**Bewusste Designentscheidungen (Senior-Sicht):**
- **Service-Schicht** (`services.py`): die gesamte Geschäftslogik/Statusmaschine
  liegt gebündelt und testbar an einer Stelle – nicht verstreut in Views.
- **12-Factor-Konfiguration**: alle Secrets/DB/E-Mail über Umgebungsvariablen;
  lokal läuft alles ohne Konfiguration mit SQLite, in Docker automatisch Postgres.
- **Tokenbasierte Behördenentscheidung** mit `secrets.token_urlsafe` statt
  Behördenkonten – niedrigschwellig und genau wie gefordert.
- **Audit-Log** für Nachvollziehbarkeit der behördlichen Entscheidungen.

**Empfehlungen für den Produktivausbau** (bewusst noch nicht umgesetzt):
- E-Mail-Versand und PDF-Erzeugung in eine **Task-Queue** (Celery + Redis)
  auslagern, sobald Last/Versandvolumen steigen.
- Behörden-Logins mit feingranularen Rechten (django-guardian) statt nur `is_staff`.
- Word-Vorlagen (`python-docx`) für amtliche Layouts, signierte PDFs.
- automatische Quarantänezonen-Prüfung über Geodaten/GIS statt manuellem Flag.

---

## 3. Projektstruktur

```
veterinaerportal/        # Django-Projekt (Settings, URLs, WSGI)
antraege/                # Haupt-App
├── models.py            # Datenmodell (Antrag, Beprobung, Zustimmung, ...)
├── services.py          # Workflow-Engine (Kernlogik, Statusmaschine)
├── emails.py            # E-Mail-Benachrichtigungen
├── pdf.py               # PDF-Erzeugung (eine Seite je Fahrzeug)
├── forms.py             # Formulare + Fahrzeug-Formset
├── views.py             # HTTP-Schicht
├── admin.py             # Backoffice für das Veterinäramt
├── tests.py             # automatisierte Workflow-Tests
└── management/commands/demo_daten.py   # Beispiel-Stammdaten
templates/               # Bootstrap-Oberfläche
Dockerfile, docker-compose.yml, nginx/, entrypoint.sh, .env.example
```

---

## 4. Schnellstart lokal (ohne Docker, SQLite)

```bash
# 1. virtuelle Umgebung
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate

# 2. Abhängigkeiten
pip install -r requirements.txt

# 3. Datenbank anlegen
python manage.py migrate

# 4. Beispiel-Stammdaten (Landkreise + Demo-Nutzer)
python manage.py demo_daten
#   -> Antragsteller:  antragsteller / demo12345
#   -> Sachbearbeiter: sachbearbeiter / demo12345

# 5. (optional) eigenen Admin anlegen
python manage.py createsuperuser

# 6. Server starten
python manage.py runserver
```

Aufrufen: <http://127.0.0.1:8000/>

Da im Entwicklungsmodus kein Mailserver konfiguriert ist, werden **E-Mails in
die Konsole** geschrieben – die Behörden-Entscheidungslinks lassen sich dort
direkt kopieren und im Browser öffnen.

**Wichtige Seiten**

| Pfad | Zweck |
|------|-------|
| `/` | Startseite |
| `/register/`, `/login/` | Registrierung / Login (Antragsteller) |
| `/antrag/neu/` | Antrag inkl. Fahrzeuge erfassen |
| `/antrag/meine/` | eigene Anträge |
| `/dashboard/` | Amts-Dashboard (nur Staff) |
| `/zustimmung/<token>/` | Behörden-Entscheidung (per E-Mail-Link) |
| `/admin/` | Django-Admin (Stammdaten, Audit-Log) |

---

## 5. Betrieb mit Docker (empfohlen für Produktion)

Voraussetzung: Docker + Docker Compose.

```bash
# 1. Konfiguration anlegen und anpassen (Secret, DB-Passwort, Hosts)
cp .env.example .env
#   DJANGO_SECRET_KEY z. B. erzeugen mit:
python -c "import secrets; print(secrets.token_urlsafe(50))"

# 2. Container bauen und starten (db + web + nginx)
docker compose up -d --build

# 3. Beispiel-Stammdaten laden (optional)
docker compose exec web python manage.py demo_daten

# 4. Admin-Konto anlegen
docker compose exec web python manage.py createsuperuser
```

Aufrufen: <http://localhost:8080/> (Port via `HTTP_PORT` in `.env`).

Der Container-Entrypoint führt bei jedem Start automatisch `migrate` und
`collectstatic` aus und wartet, bis PostgreSQL erreichbar ist. Migrationen,
Static-Dateien und generierte PDFs liegen in benannten Docker-Volumes
(`pgdata`, `static`, `media`).

**Nützliche Befehle**

```bash
docker compose logs -f web      # Anwendungs-Logs (inkl. E-Mail-Ausgabe im Dev)
docker compose down             # stoppen
docker compose down -v          # stoppen + Daten-Volumes löschen
```

**Hinweise für echten Produktivbetrieb**
- `DJANGO_DEBUG=0`, starken `DJANGO_SECRET_KEY`, korrekte `DJANGO_ALLOWED_HOSTS`
  und `DJANGO_CSRF_TRUSTED_ORIGINS` setzen.
- echten SMTP-Server über `EMAIL_HOST`/`EMAIL_*` konfigurieren.
- HTTPS in `nginx/default.conf` ergänzen (z. B. Let's Encrypt) und
  `PORTAL_BASE_URL` auf die öffentliche HTTPS-Adresse setzen.

---

## 6. Tests

```bash
python manage.py test
```

Die Suite prüft die fachlich kritischen Pfade: Initialisierung, Genehmigung nur
bei negativem Labor + vollständiger Zustimmung, Ablehnung durch eine Behörde
oder positives Labor, Generalgenehmigung-Automatik sowie den tokenbasierten
Entscheidungs-Endpunkt ohne Login.
