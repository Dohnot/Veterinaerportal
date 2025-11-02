from django import forms
from .models import Transportantrag
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

class TransportantragForm(forms.ModelForm):
    class Meta:
        model = Transportantrag
        fields = ['tierart', 'anzahl', 'grund']

class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')
