"""
Zentrale URL-Konfiguration des Projekts.

Bindet das Django-Admin sowie die App ``antraege`` ein. Im Entwicklungsmodus
(DEBUG=True) werden zusätzlich die unter MEDIA_ROOT generierten Dateien
(z. B. Genehmigungs-PDFs) ausgeliefert; in Produktion übernimmt das nginx.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

# Sprechender Titel im Django-Admin.
admin.site.site_header = "Veterinärportal – Verwaltung"
admin.site.site_title = "Veterinärportal"
admin.site.index_title = "Vorgangsverwaltung"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("antraege.urls")),
]

# Medien-Dateien nur im Entwicklungsbetrieb über Django ausliefern.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
