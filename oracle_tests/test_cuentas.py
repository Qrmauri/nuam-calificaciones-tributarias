"""Integración real. Ejecutar solo contra un esquema de pruebas Oracle autorizado."""

import secrets
import re
from django.core import mail

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from cuentas.access import filtrar_por_corredor
from cuentas.bloqueo import BackendConBloqueo
from cuentas.models import Corredor, Usuario


class OracleCuentasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = secrets.token_urlsafe(32)
        cls.a = Corredor.objects.create(nombre="Corredor A ficticio")
        cls.b = Corredor.objects.create(nombre="Corredor B ficticio")
        cls.operador = Usuario.objects.create_user(
            username="operador_a", password=cls.password, rol="OPERADOR", corredor=cls.a
        )
        cls.otro = Usuario.objects.create_user(
            username="operador_b", password=cls.password, rol="OPERADOR", corredor=cls.b
        )
        cls.admin = Usuario.objects.create_user(username="administrador", password=cls.password, rol="ADMIN", email="admin@example.invalid")

    def ingresar(self, username="operador_a", **extra):
        response = self.client.post(
            reverse("cuentas:ingresar"), {"username": username, "password": self.password, **extra}
        )
        if username == "administrador" and response.status_code == 302:
            code = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()
            return self.client.post(reverse("cuentas:verificar-otp"), {"codigo": code})
        return response

    def test_real_login_session_and_query_isolation(self):
        self.assertEqual(self.ingresar(corredor_id=self.b.pk).status_code, 302)
        self.assertEqual(self.client.session["corredor_id"], self.a.pk)
        response = self.client.get(reverse("cuentas:mi-corredor"), {"corredor_id": self.b.pk})
        self.assertEqual(response.json(), {"id": self.a.pk, "nombre": self.a.nombre})

    def test_queryset_excludes_other_corredor(self):
        self.ingresar()
        request = self.client.get(reverse("cuentas:cuenta")).wsgi_request
        users = filtrar_por_corredor(get_user_model().objects.all(), request)
        self.assertEqual(list(users.values_list("pk", flat=True)), [self.operador.pk])

    def test_corredor_change_invalidates_old_session(self):
        self.ingresar()
        Usuario.objects.filter(pk=self.operador.pk).update(corredor=self.b)
        self.assertEqual(self.client.get(reverse("cuentas:cuenta")).status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_forged_session_corredor_is_denied(self):
        self.ingresar()
        session = self.client.session
        session["corredor_id"] = self.b.pk
        session.save()
        self.assertEqual(self.client.get(reverse("cuentas:cuenta")).status_code, 403)

    def test_admin_cannot_use_local_corredor_endpoint(self):
        self.ingresar(username="administrador")
        self.assertIsNone(self.client.session["corredor_id"])
        self.assertEqual(self.client.get(reverse("cuentas:mi-corredor")).status_code, 403)

    def test_account_is_loaded_with_its_corredor_in_one_query(self):
        with self.assertNumQueries(1):
            user = BackendConBloqueo().get_user(self.operador.pk)
            self.assertEqual(user.corredor.nombre, self.a.nombre)
        with self.assertNumQueries(1):
            self.assertIsNone(BackendConBloqueo().get_user(self.admin.pk).corredor)
        Usuario.objects.filter(pk=self.operador.pk).update(is_active=False)
        self.assertIsNone(BackendConBloqueo().get_user(self.operador.pk))
        self.assertIsNone(BackendConBloqueo().get_user(0))

    def test_header_names_only_the_corredor_of_the_account(self):
        self.ingresar()
        response = self.client.get(reverse("calificaciones:listado"))
        self.assertContains(response, f"<span>Corredor: {self.a.nombre}</span>")
        self.assertNotContains(response, self.b.nombre)

    def test_expired_session_on_confirm_returns_to_list_with_notice(self):
        self.ingresar()
        Session.objects.all().delete()
        destino = self.client.post(reverse("calificaciones:confirmar"), {"token": "x"}).url
        response = self.client.post(destino, {"username": "operador_a", "password": self.password}, follow=True)
        self.assertRedirects(response, reverse("calificaciones:listado"))
        self.assertContains(response, "la operación no se confirmó")

    def test_invalid_credentials_do_not_create_authenticated_session(self):
        response = self.client.post(
            reverse("cuentas:ingresar"), {"username": "operador_a", "password": secrets.token_urlsafe(32)}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_clears_session(self):
        self.ingresar()
        response = self.client.post(reverse("cuentas:salir"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertNotIn("corredor_id", self.client.session)

    def test_database_rejects_invalid_role_corredor_combination(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.filter(pk=self.operador.pk).update(corredor=None)

    def test_inactive_user_cannot_log_in(self):
        Usuario.objects.filter(pk=self.operador.pk).update(is_active=False)
        self.ingresar()
        self.assertNotIn("_auth_user_id", self.client.session)
