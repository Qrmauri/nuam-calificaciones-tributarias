from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from cuentas.models import Corredor, Usuario


class UsuarioModelTests(SimpleTestCase):
    def test_custom_user_model_is_active(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "cuentas.Usuario")
        self.assertIs(get_user_model(), Usuario)

    def test_operator_without_broker_is_rejected(self):
        usuario = Usuario(username="op", rol=Usuario.Rol.OPERADOR)
        with self.assertRaises(ValidationError) as error:
            usuario.clean()
        self.assertIn("corredor", error.exception.message_dict)

    def test_admin_without_broker_is_allowed(self):
        Usuario(username="admin", rol=Usuario.Rol.ADMIN).clean()

    def test_operator_with_broker_is_allowed(self):
        corredor = Corredor(id=1, rut="76.000.000-0", razon_social="Corredor de prueba")
        Usuario(username="op", rol=Usuario.Rol.OPERADOR, corredor=corredor).clean()

    def test_database_constraint_mirrors_validation(self):
        names = [constraint.name for constraint in Usuario._meta.constraints]
        self.assertIn("usuario_corredor_requerido_salvo_admin", names)
