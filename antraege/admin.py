from django.contrib import admin
from .models import Transportantrag

@admin.register(Transportantrag)
class TransportantragAdmin(admin.ModelAdmin):
    list_display = ('id','tierart','anzahl','antragsteller','status','datum')
    list_filter = ('status','tierart')
    search_fields = ('antragsteller__username','tierart')
