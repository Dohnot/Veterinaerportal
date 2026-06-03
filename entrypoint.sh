#!/bin/sh
# ---------------------------------------------------------------------------
# Container-Entrypoint des Veterinärportals.
#
# Aufgaben bei jedem Start:
#   1. Auf die Datenbank warten (Postgres im Docker-Netzwerk).
#   2. Datenbank-Migrationen ausführen.
#   3. Statische Dateien einsammeln (collectstatic) für WhiteNoise/nginx.
#   4. Das eigentliche Kommando (Gunicorn) starten.
# ---------------------------------------------------------------------------
set -e

# (1) Warten, bis PostgreSQL erreichbar ist (nur wenn Postgres konfiguriert ist).
if [ -n "$POSTGRES_DB" ]; then
  echo "Warte auf PostgreSQL unter ${POSTGRES_HOST:-db}:${POSTGRES_PORT:-5432} ..."
  python - <<'PYEOF'
import os, time, socket
host = os.environ.get("POSTGRES_HOST", "db")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
for versuch in range(60):
    try:
        with socket.create_connection((host, port), timeout=2):
            print("PostgreSQL ist erreichbar.")
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("PostgreSQL nicht erreichbar – Abbruch.")
PYEOF
fi

# (2) Migrationen anwenden.
echo "Wende Datenbank-Migrationen an ..."
python manage.py migrate --noinput

# (3) Statische Dateien einsammeln.
echo "Sammle statische Dateien ein ..."
python manage.py collectstatic --noinput

# (4) Übergebenes Kommando (CMD) ausführen, z. B. Gunicorn.
echo "Starte Anwendung: $@"
exec "$@"
