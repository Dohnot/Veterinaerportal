"""
URL-Konfiguration der App ``antraege``.

Die Routen sind nach Zielgruppe gruppiert: allgemein, Antragsteller,
Sachbearbeiter und die öffentliche (tokenbasierte) Behördenentscheidung.
"""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    # --- Allgemein -------------------------------------------------------
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    # --- Antragsteller ---------------------------------------------------
    path("antrag/neu/", views.antrag_neu, name="antrag_neu"),
    path("antrag/meine/", views.meine_antraege, name="meine_antraege"),
    path("antrag/<int:pk>/", views.antrag_detail, name="antrag_detail"),
    path("antrag/<int:pk>/pdf/", views.antrag_pdf, name="antrag_pdf"),
    # --- Sachbearbeiter (Veterinäramt) -----------------------------------
    path("dashboard/", views.dashboard, name="dashboard"),
    path(
        "antrag/<int:pk>/labor/",
        views.laborergebnis_erfassen,
        name="laborergebnis_erfassen",
    ),
    # --- Öffentliche Behördenentscheidung (E-Mail-Link, tokenbasiert) ----
    path(
        "zustimmung/<str:token>/",
        views.zustimmung_entscheiden,
        name="zustimmung_entscheiden",
    ),
]
