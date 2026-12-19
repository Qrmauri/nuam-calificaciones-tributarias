from django import forms
from django.contrib.auth.forms import UsernameField
from django.contrib.auth.validators import UnicodeUsernameValidator

from cuentas.models import Corredor, Usuario

DESTINOS = (("calificaciones:listado", "Consultar calificaciones"), ("calificaciones:nuevo", "Ingreso manual"),
            ("cargas:listado", "Cargas CSV"), ("cargas:nueva", "Nueva carga CSV"),
            ("cuentas:administracion", "Administración"))


class CorredorChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.nombre} (#{obj.pk})"


class SeleccionarCorredorForm(forms.Form):
    corredor = CorredorChoiceField(label="Corredor de operación", queryset=Corredor.objects.all(), required=False,
                                   empty_label="Administración global, sin operar un corredor")
    destino = forms.ChoiceField(label="Continuar a", choices=DESTINOS)
    token = forms.CharField(widget=forms.HiddenInput)


class UsuarioAdminForm(forms.Form):
    username = UsernameField(label="Nombre de usuario", max_length=150, validators=[UnicodeUsernameValidator()])
    first_name = forms.CharField(label="Nombre", max_length=150, required=False)
    email = forms.EmailField(label="Correo de verificación", required=False,
        help_text="Obligatorio para ADMIN y para las cuentas con verificación por correo.")
    otp_habilitado = forms.BooleanField(label="Pedir código por correo al ingresar", required=False,
        help_text="Opcional para OPERADOR y REVISION. ADMIN siempre debe verificar su correo.")
    rol = forms.ChoiceField(label="Rol", choices=Usuario.Rol.choices)
    is_active = forms.BooleanField(label="Cuenta activa", initial=True, required=False)
    asignar_corredor = forms.BooleanField(label="Asignar al corredor activo", required=False,
        help_text="Al editar, conserva el corredor actual salvo que marques esta opción. ADMIN siempre es global.")
    token = forms.CharField(widget=forms.HiddenInput)

    def __init__(self, *args, crear=False, **kwargs):
        super().__init__(*args, **kwargs)
        if crear:
            self.fields.pop("asignar_corredor")
            self.fields["password1"] = forms.CharField(label="Contraseña inicial", max_length=128, strip=False,
                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
            self.fields["password2"] = forms.CharField(label="Repetir contraseña", max_length=128, strip=False,
                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean(self):
        datos = super().clean()
        if (datos.get("rol") == "ADMIN" or datos.get("otp_habilitado")) and not datos.get("email"):
            self.add_error("email", "Indica el correo que recibirá el código.")
        return datos


class RestablecerClaveForm(forms.Form):
    password1 = forms.CharField(label="Nueva contraseña", max_length=128, strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Repetir contraseña", max_length=128, strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    token = forms.CharField(widget=forms.HiddenInput)


class CorredorAdminForm(forms.Form):
    nombre = forms.CharField(label="Nombre del corredor", max_length=100)
    token = forms.CharField(widget=forms.HiddenInput)
