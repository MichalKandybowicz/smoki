from django import forms

from .models import Keeper


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Keeper
        fields = ['description']
        labels = {'description': 'O mnie'}
        help_texts = {'description': 'Maksymalnie 2000 znaków. Opis widzą inni gracze.'}
        widgets = {'description': forms.Textarea(attrs={'rows': 8, 'maxlength': 2000})}
        error_messages = {'description': {'max_length': 'Opis może mieć maksymalnie 2000 znaków.'}}
