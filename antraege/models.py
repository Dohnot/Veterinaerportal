from django.db import models
from django.contrib.auth.models import User

class Transportantrag(models.Model):
    STATUS_CHOICES = [
        ('offen', 'Offen'),
        ('genehmigt', 'Genehmigt'),
        ('abgelehnt', 'Abgelehnt'),
    ]
    antragsteller = models.ForeignKey(User, on_delete=models.CASCADE)
    tierart = models.CharField(max_length=100)
    anzahl = models.PositiveIntegerField()
    grund = models.TextField()
    datum = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='offen')

    def __str__(self):
        return f"{self.tierart} ({self.status})"
