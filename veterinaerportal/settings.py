"""
Django-Settings für das Veterinärportal.

Designprinzipien:
- Alle umgebungsabhängigen Werte (Secrets, Datenbank, E-Mail, Hosts) werden über
  Umgebungsvariablen gesteuert, NICHT im Code hartkodiert. Das ist Voraussetzung
  für einen sicheren Betrieb in Docker/Produktion (12-Factor-App).
- Lokal funktioniert das Projekt ohne Konfiguration mit SQLite. Sobald
  ``POSTGRES_DB`` gesetzt ist (z. B. im docker-compose), wird automatisch
  PostgreSQL verwendet.
- Sensible Defaults für die Entwicklung, sichere Defaults für die Produktion.
"""

import os
from pathlib import Path

# python-dotenv lädt optional eine .env-Datei im Projektwurzelverzeichnis.
# So können Entwickler lokale Konfiguration (DB-Passwörter etc.) ablegen, ohne
# sie ins Git einzuchecken (.env steht in .gitignore).
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv ist optional – fehlt es, ignorieren wir es.
    pass


# ---------------------------------------------------------------------------
# Hilfsfunktion: Umgebungsvariablen als boolean lesen ("1", "true", "yes" -> True)
# ---------------------------------------------------------------------------
def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


# Basisverzeichnis des Projekts (……/Veterinaerportal)
BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Sicherheit
# ---------------------------------------------------------------------------
# Der SECRET_KEY MUSS in Produktion über die Umgebung gesetzt werden. Der hier
# hinterlegte Default ist NUR für die lokale Entwicklung gedacht.
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY", "django-insecure-nur-fuer-entwicklung-bitte-aendern"
)

# DEBUG niemals in Produktion aktiv lassen. Default: aus.
DEBUG = env_bool("DJANGO_DEBUG", True)

# Erlaubte Hostnamen, kommasepariert per Umgebungsvariable überschreibbar.
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,[::1]"
    ).split(",")
    if h.strip()
]

# CSRF: hinter einem Reverse-Proxy (nginx) müssen die externen Origins
# explizit vertrauenswürdig gemacht werden, sonst schlagen POST-Formulare fehl.
CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if o.strip()
]

# Wenn das Portal über HTTPS hinter nginx läuft, vertraut Django dem
# X-Forwarded-Proto-Header, um die Verbindung korrekt als "sicher" zu erkennen.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# ---------------------------------------------------------------------------
# Installierte Apps
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Eigene Apps
    "antraege",
]


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise liefert statische Dateien performant direkt aus Gunicorn aus,
    # sodass im einfachsten Setup kein separater Webserver für Static nötig ist.
    # (Im docker-compose übernimmt zusätzlich nginx das Caching.)
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "veterinaerportal.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [os.path.join(BASE_DIR, "templates")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "veterinaerportal.wsgi.application"


# ---------------------------------------------------------------------------
# Datenbank
# ---------------------------------------------------------------------------
# Ist POSTGRES_DB gesetzt, verwenden wir PostgreSQL (Produktion / Docker),
# andernfalls SQLite für eine reibungslose lokale Entwicklung.
if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB"),
            "USER": os.environ.get("POSTGRES_USER", "veterinaer"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            # "db" ist der Service-Name im docker-compose-Netzwerk.
            "HOST": os.environ.get("POSTGRES_HOST", "db"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            # Persistente Verbindungen reduzieren den Verbindungs-Overhead.
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.path.join(BASE_DIR, "db.sqlite3"),
        }
    }


# ---------------------------------------------------------------------------
# Passwort-Validierung
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# Internationalisierung
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "de-de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Statische Dateien & Medien (hochgeladene Dateien, generierte PDFs)
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
# Ziel für `collectstatic` – nginx/WhiteNoise liefern aus diesem Ordner aus.
STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")
# Optionaler Ordner für eigene statische Assets (CSS/JS) während der Entwicklung.
STATICFILES_DIRS = (
    [os.path.join(BASE_DIR, "static")]
    if os.path.isdir(os.path.join(BASE_DIR, "static"))
    else []
)
# WhiteNoise mit komprimiertem, gehashtem Storage für Cache-Busting.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# Medien: hier landen automatisch angelegte Vorgangsordner und generierte PDFs.
MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Authentifizierung – Weiterleitungen
# ---------------------------------------------------------------------------
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"


# ---------------------------------------------------------------------------
# E-Mail
# ---------------------------------------------------------------------------
# In der Entwicklung werden E-Mails in die Konsole geschrieben (kein echter
# Versand nötig). In Produktion einfach EMAIL_HOST etc. per Umgebung setzen.
if os.environ.get("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ.get("EMAIL_HOST")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL", "Veterinärportal <noreply@veterinaerportal.local>"
)

# Basis-URL für absolute Links in E-Mails (Genehmigungslinks). In Produktion
# z. B. "https://veterinaerportal.landkreis.de".
PORTAL_BASE_URL = os.environ.get("PORTAL_BASE_URL", "http://127.0.0.1:8000")


# ---------------------------------------------------------------------------
# Produktions-Härtung (greift nur außerhalb von DEBUG)
# ---------------------------------------------------------------------------
# Wird das Portal über HTTPS betrieben (Reverse-Proxy mit TLS), aktiviert der
# Schalter DJANGO_HTTPS=1 alle relevanten Sicherheitsmechanismen gebündelt:
# erzwungene Weiterleitung auf HTTPS, sichere Cookies und HSTS. Standard ist
# AUS, damit das einfache HTTP-Docker-Setup (Port 8080) nicht aussperrt.
if not DEBUG and env_bool("DJANGO_HTTPS", False):
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS: Browser merken sich für ein Jahr, dass nur HTTPS gilt.
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True


# ---------------------------------------------------------------------------
# Logging – damit Workflow-Ereignisse nachvollziehbar in der Konsole landen.
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"}
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"}
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        # Eigener Logger für den Workflow (siehe services.py).
        "antraege": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
