from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

class IngresoForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Usuario o contraseña incorrectos.",
        "inactive": "Usuario o contraseña incorrectos.",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        try:
            user.clean()
        except ValidationError as exc:
            raise ValidationError(self.error_messages["invalid_login"], code="invalid_login") from exc


class CodigoOTPForm(forms.Form):
    codigo = forms.RegexField(label="Código de verificación", regex=r"\A[0-9]{6}\Z", max_length=6,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code",
                                     "pattern": "[0-9]{6}", "autofocus": True}),
        error_messages={"invalid": "Escribe los seis números del código."})
