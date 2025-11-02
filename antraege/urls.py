from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', views.home, name='home'),
    path('antrag-neu/', views.antrag_neu, name='antrag_neu'),
    path('meine-antraege/', views.meine_antraege, name='meine_antraege'),
    path('antrag/<int:pk>/', views.antrag_detail, name='antrag_detail'),
    path('genehmige/<int:pk>/', views.genehmigen, name='genehmigen'),
    path('pdf/<int:pk>/', views.antrag_pdf, name='antrag_pdf'),
    path('register/', views.register, name='register'),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='home'), name='logout'),
]
