from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

# Un solo mensaje para usuario inexistente, clave incorrecta, cuenta inactiva o
# bloqueada: no revela qué parte falló ni qué cuentas existen.
ERROR_INGRESO = "Error de inicio de sesión."


class IngresoForm(AuthenticationForm):
    error_messages = {
        "invalid_login": ERROR_INGRESO,
        "inactive": ERROR_INGRESO,
    }
    # Mismo largo máximo que al crear o restablecer contraseñas (cuentas/admin_forms.py).
    password = forms.CharField(label="Contraseña", strip=False, max_length=128,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.setdefault("autocomplete", "username")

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
