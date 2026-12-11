from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import Client, TestCase
from django.urls import reverse

from auditoria.models import LogOperacion
from calificaciones.forms import IngresoManualForm
from calificaciones.models import Calificacion, FactorCalificacion
from calificaciones.services import confirmar_ingreso, preparar_ingreso
from cuentas.models import Corredor, Usuario
from tests.test_ingreso_manual import datos_ingreso


class OracleCalificacionesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredor.objects.create(nombre="A ficticio fase 4")
        cls.b = Corredor.objects.create(nombre="B ficticio fase 4")
        for name, rol, corredor in (("op_a", "OPERADOR", cls.a), ("op_b", "OPERADOR", cls.b),
                                    ("rev_a", "REVISION", cls.a), ("auditor", "ADMIN", None)):
            setattr(cls, name, Usuario.objects.create_user(username=name, rol=rol, corredor=corredor))

    def sesion(self, usuario="op_a", cliente=None):
        cliente = cliente or self.client
        user = getattr(self, usuario)
        cliente.force_login(user)
        session = cliente.session
        session["corredor_id"] = user.corredor_id
        session.save()
        return cliente.get(reverse("cuentas:cuenta")).wsgi_request

    def alta(self, usuario="op_a", modo="MONTOS", **extra):
        request = self.sesion(usuario)
        form = IngresoManualForm(datos_ingreso(modo, **extra))
        self.assertTrue(form.is_valid(), form.errors)
        token = preparar_ingreso(request, form)
        item, _ = confirmar_ingreso(request, token)
        return item

    def previa(self, **extra):
        response = self.client.post(reverse("calificaciones:nuevo"), datos_ingreso(**extra))
        self.assertEqual(response.status_code, 200)
        return response.context["token"]

    def test_preview_edit_and_cancel_do_not_create_calification_or_log(self):
        self.sesion()
        token = self.previa()
        response = self.client.post(reverse("calificaciones:nuevo"), {"accion": "editar", "token": token})
        self.assertContains(response, "Calcular y revisar")
        self.assertEqual(response.context["form"]["f8"].value(), "60")
        self.client.get(reverse("calificaciones:listado"))
        self.assertEqual(Calificacion.objects.count(), 0)
        self.assertEqual(LogOperacion.objects.count(), 0)

    def test_confirm_writes_26_factors_and_audit_in_same_oracle_database(self):
        self.sesion()
        token = self.previa(corredor_id=self.b.pk, secuencia="1", usuario_id=self.op_b.pk)
        response = self.client.post(reverse("calificaciones:confirmar"), {"token": token, "corredor_id": self.b.pk, "f8": "1"})
        item = Calificacion.objects.get()
        self.assertRedirects(response, reverse("calificaciones:detalle", args=[item.pk]))
        self.assertEqual(item.corredor_id, self.a.pk)
        self.assertGreater(item.secuencia, 10000)
        self.assertEqual(item.factores.count(), 26)
        self.assertEqual(item.factores.get(numero=8).valor, Decimal("0.60000000"))
        log = LogOperacion.objects.get()
        self.assertEqual(log.usuario_id, self.op_a.pk)
        self.assertEqual(log.corredor_id, self.a.pk)
        self.assertEqual(log.despues["factores"]["25"], "0.20000000")
        self.assertEqual(log.antes, {})
        self.assertEqual(connection.vendor, "oracle")

    def test_audit_failure_rolls_back_calification_and_all_factors(self):
        request = self.sesion()
        token = preparar_ingreso(request, IngresoManualForm(datos_ingreso()))
        with patch("calificaciones.services.AuditoriaService.registrar_alta", side_effect=DatabaseError("fallo simulado")):
            with self.assertRaises(DatabaseError):
                confirmar_ingreso(request, token)
        self.assertEqual(Calificacion.objects.count(), 0)
        self.assertEqual(FactorCalificacion.objects.count(), 0)
        self.assertEqual(LogOperacion.objects.count(), 0)

    def test_real_failed_audit_insert_rolls_back_all_previous_inserts(self):
        request = self.sesion()
        token = preparar_ingreso(request, IngresoManualForm(datos_ingreso()))
        # Usuario inexistente: Oracle rechaza la FK al insertar el log.
        from auditoria.services import AuditoriaService
        original = AuditoriaService.registrar_alta
        def invalidar_actor(**kwargs):
            kwargs["usuario_id"] = 9999999999
            return original(**kwargs)
        # Las FK de Django en Oracle son diferidas: forzar comprobación durante el INSERT.
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        try:
            with patch("calificaciones.services.AuditoriaService.registrar_alta", side_effect=invalidar_actor):
                with self.assertRaises(IntegrityError):
                    confirmar_ingreso(request, token)
        finally:
            with connection.cursor() as cursor:
                cursor.execute("SET CONSTRAINTS ALL DEFERRED")
        self.assertEqual(Calificacion.objects.count(), 0)
        self.assertEqual(FactorCalificacion.objects.count(), 0)

    def test_repeated_confirmation_is_idempotent_and_new_preview_gets_new_sequence(self):
        request = self.sesion()
        token = preparar_ingreso(request, IngresoManualForm(datos_ingreso()))
        item, created = confirmar_ingreso(request, token)
        again, created_again = confirmar_ingreso(request, token)
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(item.pk, again.pk)
        self.assertEqual(LogOperacion.objects.count(), 1)
        second = self.alta()
        self.assertNotEqual(item.secuencia, second.secuencia)

    def test_direct_factors_store_no_fabricated_amounts(self):
        item = self.alta(modo="FACTORES", f25="0.00000001", f26="0.00000000")
        self.assertIsNone(item.base_calculo)
        self.assertFalse(item.factores.exclude(monto__isnull=True).exists())
        self.assertEqual(item.factores.get(numero=25).valor, Decimal("0.00000001"))

    def test_tampered_expired_or_other_user_tokens_cannot_write(self):
        request = self.sesion()
        token = preparar_ingreso(request, IngresoManualForm(datos_ingreso()))
        with self.assertRaises(ValidationError):
            confirmar_ingreso(request, token + "alterado")
        with patch("django.core.signing.time.time", return_value=0):
            expired = preparar_ingreso(request, IngresoManualForm(datos_ingreso()))
        with self.assertRaises(ValidationError):
            confirmar_ingreso(request, expired)
        request_b = self.sesion("op_b")
        with self.assertRaises(PermissionDenied):
            confirmar_ingreso(request_b, token)
        self.assertEqual(Calificacion.objects.count(), 0)

    def test_changed_role_is_checked_again_at_commit(self):
        request = self.sesion()
        token = preparar_ingreso(request, IngresoManualForm(datos_ingreso()))
        Usuario.objects.filter(pk=self.op_a.pk).update(rol="REVISION")
        with self.assertRaises(PermissionDenied):
            confirmar_ingreso(request, token)
        self.assertEqual(Calificacion.objects.count(), 0)

    def test_read_and_detail_are_tenant_scoped_even_with_forged_query(self):
        own = self.alta(instrumento="SOLO-A")
        other = self.alta("op_b", instrumento="SOLO-B")
        self.sesion("op_a")
        response = self.client.get(reverse("calificaciones:listado"), {"corredor_id": self.b.pk})
        self.assertContains(response, "SOLO-A")
        self.assertNotContains(response, "SOLO-B")
        self.assertEqual(self.client.get(reverse("calificaciones:detalle", args=[other.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("calificaciones:detalle", args=[own.pk])).status_code, 200)

    def test_filters_and_invalid_filters(self):
        self.alta(instrumento="PRUEBA-ACC")
        self.alta(instrumento="PRUEBA-CFI", mercado="CFI")
        response = self.client.get(reverse("calificaciones:listado"), {"mercado": "CFI", "ejercicio": "2026", "instrumento": "prueba"})
        self.assertContains(response, "PRUEBA-CFI")
        self.assertNotContains(response, "PRUEBA-ACC")
        response = self.client.get(reverse("calificaciones:listado"), {"ejercicio": "invalido"})
        self.assertEqual(response.context["pagina"].paginator.count, 0)

    def test_roles_and_global_vs_local_audit(self):
        own = self.alta(instrumento="SOLO-A")
        self.alta("op_b", instrumento="SOLO-B")
        foreign_log = LogOperacion.objects.exclude(corredor=self.a).get()
        self.sesion("rev_a")
        self.assertEqual(self.client.get(reverse("calificaciones:nuevo")).status_code, 403)
        self.assertEqual(self.client.post(reverse("calificaciones:confirmar"), {}).status_code, 403)
        self.assertEqual(self.client.get(reverse("calificaciones:detalle", args=[own.pk])).status_code, 200)
        response = self.client.get(reverse("auditoria:listado"))
        self.assertContains(response, "SOLO-A")
        self.assertNotContains(response, "SOLO-B")
        self.assertEqual(self.client.get(reverse("auditoria:detalle", args=[foreign_log.pk])).status_code, 404)
        self.sesion("auditor")
        self.assertEqual(self.client.get(reverse("calificaciones:listado")).status_code, 302)
        response = self.client.get(reverse("auditoria:listado"))
        self.assertContains(response, "SOLO-A")
        self.assertContains(response, "SOLO-B")
        self.assertEqual(self.client.get(reverse("auditoria:detalle", args=[foreign_log.pk])).status_code, 200)
        self.sesion("op_a")
        self.assertEqual(self.client.get(reverse("auditoria:listado")).status_code, 403)

    def test_append_only_is_enforced_in_orm_and_raw_oracle_sql(self):
        self.alta()
        log = LogOperacion.objects.get()
        for method in (log.save, log.delete, lambda: LogOperacion.objects.all().update(operacion="X"), lambda: LogOperacion.objects.all().delete()):
            with self.assertRaises(PermissionDenied):
                method()
        for sql in ("UPDATE LOG_OPERACION SET OPERACION='X' WHERE ID=%s", "DELETE FROM LOG_OPERACION WHERE ID=%s"):
            with self.assertRaisesMessage(DatabaseError, "ORA-20001"), transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(sql, [log.pk])
        self.assertEqual(LogOperacion.objects.get().operacion, "ALTA_MANUAL")

    def test_unique_event_and_factor_constraints(self):
        item = self.alta()
        with self.assertRaises(IntegrityError), transaction.atomic():
            FactorCalificacion.objects.create(calificacion=item, numero=8, valor=0)
        with self.assertRaises(IntegrityError), transaction.atomic():
            FactorCalificacion.objects.create(calificacion=item, numero=34, valor=0)

    def test_csrf_is_required_and_confirmation_get_never_writes(self):
        client = Client(enforce_csrf_checks=True)
        self.sesion(cliente=client)
        self.assertEqual(client.post(reverse("calificaciones:nuevo"), datos_ingreso()).status_code, 403)
        self.assertEqual(client.post(reverse("calificaciones:confirmar"), {}).status_code, 403)
        self.assertEqual(client.get(reverse("calificaciones:confirmar")).status_code, 405)
        self.assertEqual(Calificacion.objects.count(), 0)
