from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, connection
from django.http import Http404
from django.test import Client, TestCase
from django.urls import reverse

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.changes import (confirmar_anulacion, confirmar_modificacion, confirmar_reactivacion,
                                    preparar_formulario)
from calificaciones.selectors import vigentes
from calificaciones.snapshots import snapshot_calificacion
from cuentas.models import Usuario
from oracle_tests.test_changes import ChangesFixture, fuente_bolsa


class ReactivarFixture(ChangesFixture):
    def anular(self, item, request=None):
        request = request or self.request()
        return confirmar_anulacion(request, preparar_formulario(request, item.pk, "ANULAR"))[0]

    def anulada(self):
        return self.anular(self.alta())


class ReactivarTests(ReactivarFixture, TestCase):
    def visibles(self, request=None):
        return list(vigentes(request or self.request()).values_list("pk", flat=True))

    def test_reactivation_restores_the_annulled_data_and_records_before_and_after(self):
        item = self.alta()
        item.refresh_from_db()
        original = snapshot_calificacion(item)
        self.anular(item)
        self.assertEqual(self.visibles(), [])
        token = preparar_formulario(self.request(), item.pk, "REACTIVAR")
        item, hecho = confirmar_reactivacion(self.request(), token)
        self.assertTrue(hecho)
        self.assertEqual(self.visibles(), [item.pk])
        log = LogOperacion.objects.get(operacion="REACTIVA_MANUAL")
        self.assertEqual((log.usuario_id, log.corredor_id, log.calificacion_id), (self.rev.pk, self.a.pk, item.pk))
        self.assertEqual((log.antes["estado"], log.antes["version"]), ("ANULADA", 2))
        self.assertEqual((log.despues["estado"], log.despues["version"]), ("VIGENTE", 3))
        item.refresh_from_db()
        self.assertEqual(snapshot_calificacion(item), {**original, "version": 3})
        self.assertEqual(log.despues, {**original, "version": 3})

    def test_repeated_confirmation_is_idempotent(self):
        item = self.anulada()
        token = preparar_formulario(self.request(), item.pk, "REACTIVAR")
        confirmar_reactivacion(self.request(), token)
        self.assertFalse(confirmar_reactivacion(self.request(), token)[1])
        self.anular(item)
        # Un envío repetido tampoco deshace una anulación posterior.
        repetida, hecho = confirmar_reactivacion(self.request(), token)
        self.assertEqual((repetida.estado, hecho), ("ANULADA", False))
        self.assertEqual(LogOperacion.objects.filter(operacion="REACTIVA_MANUAL").count(), 1)

    def test_annul_reactivate_annul_cycle_keeps_every_step(self):
        item = self.anulada()
        confirmar_reactivacion(self.request(), preparar_formulario(self.request(), item.pk, "REACTIVAR"))
        item = self.anular(item)
        self.assertEqual((item.estado, item.version), ("ANULADA", 4))
        self.assertEqual(list(LogOperacion.objects.order_by("pk").values_list("operacion", flat=True)),
                         ["ALTA_MANUAL", "ANULA_MANUAL", "REACTIVA_MANUAL", "ANULA_MANUAL"])

    def test_current_record_cannot_be_reactivated(self):
        item = self.alta()
        with self.assertRaises(ValidationError):
            preparar_formulario(self.request(), item.pk, "REACTIVAR")
        anular = preparar_formulario(self.request(), item.pk, "ANULAR")
        with self.assertRaises(PermissionDenied):
            confirmar_reactivacion(self.request(), anular)
        with self.assertRaises(Http404):
            preparar_formulario(self.request(), fuente_bolsa().pk, "REACTIVAR")

    def test_changed_version_is_rejected(self):
        item = self.anulada()
        primero, atrasado = (preparar_formulario(self.request(), item.pk, "REACTIVAR") for _ in range(2))
        confirmar_reactivacion(self.request(), primero)
        with self.assertRaises(ValidationError):
            confirmar_reactivacion(self.request(), atrasado)
        self.anular(item)
        with self.assertRaises(ValidationError):
            confirmar_reactivacion(self.request(), atrasado)
        self.assertEqual(LogOperacion.objects.filter(operacion="REACTIVA_MANUAL").count(), 1)

    def test_role_corredor_and_changed_actor_are_checked_when_saving(self):
        item = self.anulada()
        with self.assertRaises(PermissionDenied):
            preparar_formulario(self.request(self.op), item.pk, "REACTIVAR")
        with self.assertRaises(Http404):
            preparar_formulario(self.request(self.rev_b), item.pk, "REACTIVAR")
        with self.assertRaises(PermissionDenied):
            preparar_formulario(self.request(self.admin), item.pk, "REACTIVAR")
        admin = self.request(self.admin, self.a.pk)
        token = preparar_formulario(admin, item.pk, "REACTIVAR")
        admin.session["corredor_id"] = self.b.pk
        with self.assertRaises(PermissionDenied):
            confirmar_reactivacion(admin, token)
        request = self.request()
        token = preparar_formulario(request, item.pk, "REACTIVAR")
        Usuario.objects.filter(pk=self.rev.pk).update(rol="OPERADOR")
        with self.assertRaises(PermissionDenied):
            confirmar_reactivacion(request, token)
        item.refresh_from_db()
        self.assertEqual(item.estado, "ANULADA")

    def test_audit_failure_rolls_back_the_reactivation(self):
        item = self.anulada()
        token = preparar_formulario(self.request(), item.pk, "REACTIVAR")
        with patch.object(AuditoriaService, "registrar_cambio", side_effect=DatabaseError("fallo simulado")):
            with self.assertRaises(DatabaseError):
                confirmar_reactivacion(self.request(), token)
        item.refresh_from_db()
        self.assertEqual((item.estado, item.version), ("ANULADA", 2))

    def test_local_version_prevails_again_over_bolsa_only_for_its_corredor(self):
        fuente = fuente_bolsa()
        local, _ = confirmar_modificacion(self.request(), self.preview(fuente, descripcion="Ajuste del corredor A"))
        self.anular(local)
        self.assertEqual(self.visibles(), [fuente.pk])
        pendiente = self.preview(fuente)
        local, _ = confirmar_reactivacion(self.request(), preparar_formulario(self.request(), local.pk, "REACTIVAR"))
        self.assertEqual(local.descripcion, "Ajuste del corredor A")
        self.assertEqual(self.visibles(), [local.pk])
        self.assertEqual(self.visibles(self.request(self.rev_b)), [fuente.pk])
        # Una corrección de la fuente revisada antes de reactivar no pisa la versión recuperada.
        with self.assertRaises(ValidationError):
            confirmar_modificacion(self.request(), pendiente)

    def test_oracle_keeps_the_audit_trigger_valid(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT STATUS FROM USER_OBJECTS WHERE OBJECT_TYPE='TRIGGER' "
                           "AND OBJECT_NAME='LOG_OPERACION_INMUTABLE'")
            self.assertEqual(cursor.fetchone()[0], "VALID")


class ReactivarHttpTests(ReactivarFixture, TestCase):
    def login(self, user=None, corredor=None, client=None):
        client, user = client or self.client, user or self.rev
        client.force_login(user)
        session = client.session
        session["corredor_id"] = corredor if user.rol == "ADMIN" else user.corredor_id
        session.save()
        return client

    def url(self, accion, item):
        return reverse("calificaciones:"+accion, args=[item.pk])

    def test_review_and_admin_reactivate_from_history(self):
        for user, corredor in ((self.rev, None), (self.admin, self.a.pk)):
            with self.subTest(rol=user.rol):
                item = self.anulada()
                self.login(user, corredor)
                response = self.client.get(self.url("historial", item))
                self.assertContains(response, "Vigente → Anulada")
                self.assertContains(response, "Corredor: A cambios")
                self.assertNotContains(response, "Corredor de sesión")
                self.assertContains(response, self.url("reactivar", item))
                response = self.client.get(self.url("reactivar", item))
                for dato in (item.instrumento, item.ejercicio, item.fecha_pago.isoformat(), item.secuencia):
                    self.assertContains(response, f"<dd>{dato}</dd>")
                response = self.client.post(self.url("reactivar", item), {"token": response.context["token"]}, follow=True)
                self.assertRedirects(response, self.url("historial", item))
                self.assertContains(response, "Anulada → Vigente")
                self.assertNotContains(response, self.url("reactivar", item))
                self.assertEqual(self.client.get(self.url("detalle", item)).status_code, 200)

    def test_operator_sees_state_without_button_and_gets_403(self):
        item = self.anulada()
        self.login(self.op)
        response = self.client.get(self.url("historial", item))
        self.assertContains(response, "Anulada")
        self.assertNotContains(response, self.url("reactivar", item))
        self.assertEqual(self.client.get(self.url("reactivar", item)).status_code, 403)
        self.assertEqual(self.client.post(self.url("reactivar", item), {}).status_code, 403)

    def test_other_corredor_gets_404_and_admin_without_corredor_must_select(self):
        item = self.anulada()
        for user, corredor in ((self.rev_b, None), (self.admin, self.b.pk)):
            self.login(user, corredor)
            self.assertEqual(self.client.get(self.url("reactivar", item)).status_code, 404)
            self.assertEqual(self.client.post(self.url("reactivar", item), {"token": "x"}).status_code, 404)
        self.login(self.admin)
        self.assertRedirects(self.client.get(self.url("reactivar", item)),
            reverse("cuentas:seleccionar-corredor")+"?destino=calificaciones%3Alistado")
        self.assertEqual(self.client.post(self.url("reactivar", item), {}).status_code, 403)

    def test_current_altered_and_crossed_forms_are_explained_without_changes(self):
        item, otra = self.anulada(), self.anulada()
        self.login()
        token = self.client.get(self.url("reactivar", item)).context["token"]
        for destino, enviado in ((otra, token), (item, token+"x"), (item, "")):
            response = self.client.post(self.url("reactivar", destino), {"token": enviado})
            self.assertRedirects(response, self.url("historial", destino))
        self.assertEqual(LogOperacion.objects.filter(operacion="REACTIVA_MANUAL").count(), 0)
        self.client.post(self.url("reactivar", item), {"token": token})
        self.assertContains(self.client.get(self.url("reactivar", item), follow=True), "ya está vigente")
        self.assertContains(self.client.post(self.url("reactivar", item), {"token": token}, follow=True), "no se duplicó")
        self.assertEqual(LogOperacion.objects.filter(operacion="REACTIVA_MANUAL").count(), 1)

    def test_csrf_is_required(self):
        item = self.anulada()
        client = self.login(client=Client(enforce_csrf_checks=True))
        self.assertEqual(client.post(self.url("reactivar", item), {}).status_code, 403)

    def test_bolsa_history_leads_to_the_annulled_local_version(self):
        fuente = fuente_bolsa()
        local, _ = confirmar_modificacion(self.request(), self.preview(fuente))
        self.anular(local)
        self.login()
        self.assertContains(self.client.get(self.url("historial", fuente)), self.url("reactivar", local))
        self.assertContains(self.client.get(self.url("reactivar", local)), "volverá a prevalecer sobre la fuente Bolsa")
        self.login(self.rev_b)
        self.assertNotContains(self.client.get(self.url("historial", fuente)), "Reactivar")

    def test_audit_detail_explains_state_change_and_links_history_in_scope(self):
        item = self.anulada()
        confirmar_reactivacion(self.request(), preparar_formulario(self.request(), item.pk, "REACTIVAR"))
        historial = self.url("historial", item)
        for operacion, cambio in (("ANULA_MANUAL", "Vigente → Anulada"), ("REACTIVA_MANUAL", "Anulada → Vigente")):
            url = reverse("auditoria:detalle", args=[LogOperacion.objects.get(operacion=operacion).pk])
            for user, corredor, enlazado in ((self.rev, None, True), (self.admin, self.a.pk, True),
                                             (self.admin, self.b.pk, False), (self.admin, None, False)):
                with self.subTest(operacion=operacion, rol=user.rol, corredor=corredor):
                    self.login(user, corredor)
                    response = self.client.get(url)
                    self.assertContains(response, cambio)
                    self.assertNotContains(response, "fue actualizada")
                    self.assertNotContains(response, "Anterior</th>")
                    (self.assertContains if enlazado else self.assertNotContains)(response, historial)
        self.assertContains(self.client.get(reverse("auditoria:listado"), {"operacion": "REACTIVA_MANUAL"}), "Reactivación manual")
