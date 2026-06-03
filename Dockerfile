# ---------------------------------------------------------------------------
# Dockerfile für das Veterinärportal (Django + Gunicorn)
#
# Schlankes, produktionsnahes Image auf Basis von python:3.12-slim. Es enthält
# ausschließlich die Anwendung und Python-Abhängigkeiten; PostgreSQL und nginx
# laufen als eigene Container (siehe docker-compose.yml).
# ---------------------------------------------------------------------------
FROM python:3.12-slim

# Python-Umgebung: keine .pyc-Dateien, ungepufferte Ausgabe (Logs sofort sichtbar).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Systempakete: libpq für psycopg2 (PostgreSQL). build-essential nur temporär.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Zuerst nur requirements kopieren -> Docker-Layer-Caching nutzt den pip-Schritt
# erneut, solange sich die Abhängigkeiten nicht ändern.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Anwendungscode kopieren.
COPY . .

# Entrypoint vorbereiten (führt Migrationen aus und sammelt Static).
RUN chmod +x /app/entrypoint.sh

# Nicht als root laufen lassen (Sicherheit).
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
# Standard-Kommando: Gunicorn mit 3 Workern. Der Entrypoint hängt dies an.
CMD ["gunicorn", "veterinaerportal.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
