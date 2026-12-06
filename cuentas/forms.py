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
