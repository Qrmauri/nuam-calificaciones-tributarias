from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, transaction
from django.test import RequestFactory, TestCase

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.changes import (confirmar_anulacion, confirmar_modificacion, preparar_formulario,
                                    preparar_modificacion)
from calificaciones.forms import IngresoManualForm
from calificaciones.models import Calificacion, FactorCalificacion
from calificaciones.selectors import vigentes
from calificaciones.services import confirmar_ingreso, preparar_ingreso
from cuentas.models import Corredor, Usuario
from tests.test_ingreso_manual import datos_ingreso


def fuente_bolsa(instrumento="BOLSA-FICTICIA"):
    item = Calificacion.objects.create(origen="SISTEMA", corredor=None, canal_ingreso="SISTEMA",
        solicitud_id=uuid4(), ejercicio=2026, mercado="ACC", instrumento=instrumento, fecha_pago=date(2026, 1, 15),
        secuencia=1, valor_historico=100, descripcion="Fuente ficticia de Bolsa", metodo_ingreso="FACTORES",
        suma_f8_f19=1, version_reglas="desarrollo-1")
    FactorCalificacion.objects.bulk_create([FactorCalificacion(calificacion=item, numero=n,
        valor=Decimal("0.6") if n == 8 else Decimal("0.4") if n == 9 else Decimal(0)) for n in range(8, 34)])
    return item


class ChangesFixture:
    def setUp(self):
        self.a = Corredor.objects.create(nombre="A cambios")
        self.b = Corredor.objects.create(nombre="B cambios")
        self.op = Usuario.objects.create_user(username="op_cambios", rol="OPERADOR", corredor=self.a)
        self.rev = Usuario.objects.create_user(username="rev_cambios", rol="REVISION", corredor=self.a)
        self.rev_b = Usuario.objects.create_user(username="rev_b_cambios", rol="REVISION", corredor=self.b)
        self.admin = Usuario.objects.create_user(username="admin_cambios", rol="ADMIN")

    def request(self, user=None, corredor=None):
        user = user or self.rev
        request = RequestFactory().post("/calificaciones/", {"corredor_id": self.b.pk})
        request.user, request.session = user, {"corredor_id": corredor if user.rol == "ADMIN" else user.corredor_id}
        return request

    def alta(self):
        request = self.request(self.op)
        return confirmar_ingreso(request, preparar_ingreso(request, IngresoManualForm(datos_ingreso())))[0]

    def preview(self, item, request=None, **data):
        request = request or self.request()
        form = IngresoManualForm(datos_ingreso("FACTORES", instrumento=item.instrumento,
            ejercicio=str(item.ejercicio), fecha_pago=item.fecha_pago.isoformat(), mercado=item.mercado, **data))
        return preparar_modificacion(request, preparar_formulario(request, item.pk, "MODIFICAR"), form)

class ChangesTests(ChangesFixture, TestCase):
    def test_manual_change_preserves_key_records_before_after_and_replay_is_idempotent(self):
        item = self.alta()
        token = self.preview(item, descripcion="Cambio ficticio", no_inscrito="on", f8="0.5", f9="0.5")
        changed, done = confirmar_modificacion(self.request(), token)
        self.assertTrue(done)
        self.assertEqual((changed.pk, changed.corredor_id, changed.version), (item.pk, self.a.pk, 2))
        self.assertTrue(changed.no_inscrito)
        log = LogOperacion.objects.get(operacion="MODIFICA_MANUAL")
        self.assertEqual(log.antes["factores"]["8"], "0.60000000")
        self.assertEqual(log.despues["factores"]["8"], "0.50000000")
        self.assertIsNotNone(changed.modificada_en)
        self.assertFalse(confirmar_modificacion(self.request(), token)[1])
        self.assertEqual(LogOperacion.objects.filter(operacion="MODIFICA_MANUAL").count(), 1)

    def test_bolsa_overlay_is_local_and_annulling_it_reveals_original_without_deleting(self):
        source = fuente_bolsa()
        item, _ = confirmar_modificacion(self.request(), self.preview(source, descripcion="Ajuste del corredor A"))
        self.assertNotEqual(item.pk, source.pk)
        self.assertEqual(item.secuencia, source.secuencia)
        self.assertQuerySetEqual(vigentes(self.request()).values_list("pk", flat=True), [item.pk], transform=lambda x: x)
        self.assertQuerySetEqual(vigentes(self.request(self.rev_b)).values_list("pk", flat=True), [source.pk], transform=lambda x: x)
        token = preparar_formulario(self.request(), item.pk, "ANULAR")
        item, done = confirmar_anulacion(self.request(), token)
        self.assertTrue(done)
        self.assertEqual(item.estado, "ANULADA")
        self.assertEqual(Calificacion.objects.count(), 2)
        self.assertEqual(vigentes(self.request()).get().pk, source.pk)
        self.assertFalse(confirmar_anulacion(self.request(), token)[1])
        source.refresh_from_db()
        self.assertEqual(source.descripcion, "Fuente ficticia de Bolsa")
        reactivated, _ = confirmar_modificacion(self.request(), self.preview(source))
        self.assertEqual(reactivated.pk, item.pk)
        self.assertEqual(reactivated.estado, "VIGENTE")

    def test_bolsa_and_its_factors_cannot_be_updated_or_deleted_in_raw_oracle(self):
        source = fuente_bolsa()
        from django.db import connection
        commands = [("UPDATE CALIFICACION SET DESCRIPCION='X' WHERE ID=%s", source.pk),
                    ("DELETE FROM CALIFICACION WHERE ID=%s", source.pk),
                    ("UPDATE FACTOR_CALIFICACION SET VALOR=0 WHERE CALIFICACION_ID=%s", source.pk),
                    ("DELETE FROM FACTOR_CALIFICACION WHERE CALIFICACION_ID=%s", source.pk)]
        for sql, pk in commands:
            with self.subTest(sql=sql), self.assertRaisesMessage(DatabaseError, "ORA-20002"), transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(sql, [pk])
        self.assertEqual(source.factores.count(), 26)
        with self.assertRaises(PermissionDenied):
            preparar_formulario(self.request(), source.pk, "ANULAR")

    def test_audit_failure_rolls_back_change_factors_and_annulment(self):
        item = self.alta()
        token = self.preview(item, f8="0.1", f9="0.9")
        with patch.object(AuditoriaService, "registrar_cambio", side_effect=DatabaseError("fallo simulado")):
            with self.assertRaises(DatabaseError):
                confirmar_modificacion(self.request(), token)
            with self.assertRaises(DatabaseError):
                confirmar_anulacion(self.request(), preparar_formulario(self.request(), item.pk, "ANULAR"))
        item.refresh_from_db()
        self.assertEqual((item.version, item.estado), (1, "VIGENTE"))
        self.assertEqual(item.factores.get(numero=8).valor, Decimal("0.6"))
        self.assertEqual(LogOperacion.objects.count(), 1)

    def test_stale_forms_and_previews_are_rejected(self):
        item = self.alta()
        first, stale = self.preview(item), self.preview(item)
        confirmar_modificacion(self.request(), first)
        with self.assertRaises(ValidationError):
            confirmar_modificacion(self.request(), stale)
        with self.assertRaises(ValidationError):
            preparar_modificacion(self.request(), preparar_formulario(self.request(), item.pk, "MODIFICAR")+"alterado",
                                 IngresoManualForm(datos_ingreso()))

    def test_unauthorized_role_foreign_corredor_or_changed_actor_cannot_modify(self):
        item = self.alta()
        with self.assertRaises(PermissionDenied):
            preparar_formulario(self.request(self.op), item.pk, "MODIFICAR")
        from django.http import Http404
        with self.assertRaises(Http404):
            preparar_formulario(self.request(self.rev_b), item.pk, "MODIFICAR")
        request = self.request()
        token = self.preview(item, request)
        Usuario.objects.filter(pk=self.rev.pk).update(rol="OPERADOR")
        with self.assertRaises(PermissionDenied):
            confirmar_modificacion(request, token)

    def test_admin_needs_session_scope_and_signed_token_cannot_switch_corredor(self):
        item = self.alta()
        with self.assertRaises(PermissionDenied):
            preparar_formulario(self.request(self.admin), item.pk, "MODIFICAR")
        request = self.request(self.admin, self.a.pk)
        token = self.preview(item, request)
        request.session["corredor_id"] = self.b.pk
        with self.assertRaises(PermissionDenied):
            confirmar_modificacion(request, token)

    def test_manual_key_and_pending_factors_cannot_be_changed(self):
        item = self.alta()
        token = preparar_formulario(self.request(), item.pk, "MODIFICAR")
        with self.assertRaises(ValidationError):
            preparar_modificacion(self.request(), token, IngresoManualForm(datos_ingreso(instrumento="OTRO")))
        with self.assertRaises(ValidationError):
            preparar_modificacion(self.request(), token, IngresoManualForm(datos_ingreso(f34="0")))
