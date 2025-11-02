from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('antraege.urls')),
    path('', RedirectView.as_view(pattern_name='home', permanent=False)),
]
