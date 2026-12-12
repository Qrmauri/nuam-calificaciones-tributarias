"""CSV sobre calificaciones anuladas: el OPERADOR no las revive y ADMIN lo hace con aviso."""
import csv
import io
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from pymongo.errors import ServerSelectionTimeoutError

from auditoria.models import LogOperacion
from calificaciones import changes
from calificaciones.models import Calificacion
from cargas.models import Carga
from cargas.processing import confirmar_carga
from cargas.repositories.mongo import MongoValidationReportRepository
from cargas.validation import MOTIVO_ANULADA, InformeNoDisponible, hash_informe
from cuentas.models import Usuario
from oracle_tests.test_cargas import CargasFixtureMixin
from tests.test_csv_format import fila_csv

CAMBIO = {"f8": "0.5", "f9": "0.5"}


class CsvSobreAnuladasTests(CargasFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = Usuario.objects.create_user(username="cargas_admin", rol="ADMIN")
        self.request_admin = self.request_for(self.admin)
        self.request_admin.session["corredor_id"] = self.a.pk
        self.origen = confirmar_carga(self.request, self.preparar().pk)
        self.item = Calificacion.objects.get()

    def anular(self):
        request = self.request_for(self.revision)
        changes.confirmar_anulacion(request, changes.preparar_formulario(request, self.item.pk, "ANULAR"))

    def informe(self, carga):
        with MongoValidationReportRepository() as repo:
            return repo.obtener(self.request_admin, carga.pk)

    def informe_anterior(self, carga):
        """Deja el informe como lo guardaba la versión que no distinguía las anuladas."""
        validacion = self.informe(carga)["validacion"]
        validacion["filas"][0]["esperado"]["accion"] = "ACTUALIZAR"
        with MongoValidationReportRepository() as repo:
            repo._database["informes_validacion"].update_one({"carga_id": str(carga.pk)},
                                                             {"$set": {"validacion": validacion}})
        Carga.objects.filter(pk=carga.pk).update(hash_informe=hash_informe(validacion))

    def assert_sigue_anulada(self, carga):
        self.item.refresh_from_db()
        self.assertEqual((self.item.estado, self.item.version), ("ANULADA", 2))
        self.assertEqual(self.item.factores.get(numero=8).valor.to_eng_string(), "0.60000000")
        self.assertFalse(LogOperacion.objects.filter(carga=carga, calificacion=self.item).exists())

    def assert_totales(self, carga, *, creadas=0, actualizadas=0, rechazadas=0):
        self.assertEqual((carga.estado, carga.total_creadas, carga.total_actualizadas, carga.total_rechazadas, carga.pendientes),
                         ("COMPLETADA", creadas, actualizadas, rechazadas, 0))
        self.assertEqual(carga.total_leidas, creadas + actualizadas + rechazadas)

    def login(self, user):
        self.client.force_login(user)
        session = self.client.session
        session["corredor_id"] = self.a.pk
        session.save()

    def test_operator_row_is_rejected_in_preview_and_the_rest_is_loaded(self):
        self.anular()
        carga = self.preparar(fila_csv(**CAMBIO), fila_csv(instrumento="OTRO"))
        self.assertEqual((carga.estado, carga.total_validas, carga.total_rechazadas), ("LISTA", 1, 1))
        fila = self.informe(carga)["validacion"]["filas"][0]
        self.assertEqual((fila["validacion"], fila["limpio"], fila["esperado"]), ("RECHAZADA", None, None))
        self.assertEqual(fila["errores"], [{"campo": "fila", "motivo": MOTIVO_ANULADA}])
        self.login(self.op)
        for url in (reverse("cargas:detalle", args=[carga.pk]), reverse("cargas:fila", args=[carga.pk, 2])):
            self.assertContains(self.client.get(url), MOTIVO_ANULADA)
        response = self.client.get(reverse("cargas:rechazos", args=[carga.pk]))
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual([(row["fila"], row["estado"], row["campo"], row["motivo"]) for row in rows],
                         [("2", "Rechazada", "fila", MOTIVO_ANULADA)])
        carga = confirmar_carga(self.request, carga.pk)
        self.assert_totales(carga, creadas=1, rechazadas=1)
        self.assert_sigue_anulada(carga)

    def test_operator_file_with_only_annulled_rows_has_nothing_to_confirm(self):
        self.anular()
        self.assertEqual(self.preparar(fila_csv(**CAMBIO)).estado, "SIN_VALIDAS")

    def test_annulment_between_preview_and_confirmation_rejects_the_row(self):
        carga = self.preparar(fila_csv(**CAMBIO))
        self.anular()
        carga = confirmar_carga(self.request, carga.pk)
        self.assert_totales(carga, rechazadas=1)
        self.assertEqual(self.informe(carga)["resultados"]["2"]["errores"][0]["motivo"], MOTIVO_ANULADA)
        self.assert_sigue_anulada(carga)

    def test_annulment_while_the_load_is_paused_rejects_only_the_pending_row(self):
        carga = self.preparar(fila_csv(instrumento="OTRO"), fila_csv(**CAMBIO))
        with patch.object(MongoValidationReportRepository, "registrar_resultado", side_effect=ServerSelectionTimeoutError("offline")):
            with self.assertRaises(InformeNoDisponible):
                confirmar_carga(self.request, carga.pk)
        carga.refresh_from_db()
        self.assertEqual((carga.estado, carga.total_creadas), ("PAUSADA", 1))
        self.anular()
        carga = confirmar_carga(self.request, carga.pk)
        self.assert_totales(carga, creadas=1, rechazadas=1)
        self.assertEqual(self.informe(carga)["resultados"]["3"]["errores"][0]["motivo"], MOTIVO_ANULADA)
        self.assert_sigue_anulada(carga)

    def test_confirmed_row_is_not_applied_again_after_a_later_annulment(self):
        carga = self.preparar(fila_csv(**CAMBIO))
        with patch.object(MongoValidationReportRepository, "registrar_resultado", side_effect=ServerSelectionTimeoutError("offline")):
            with self.assertRaises(InformeNoDisponible):
                confirmar_carga(self.request, carga.pk)
        self.anular()
        self.assert_totales(confirmar_carga(self.request, carga.pk), actualizadas=1)
        self.item.refresh_from_db()
        self.assertEqual((self.item.estado, self.item.version), ("ANULADA", 3))

    def test_admin_is_warned_reactivates_and_the_log_keeps_both_states(self):
        self.anular()
        carga = self.preparar(fila_csv(**CAMBIO), fila_csv(instrumento="OTRO"), request=self.request_admin)
        esperado = self.informe(carga)["validacion"]["filas"][0]["esperado"]
        self.assertEqual(esperado, {"accion": "REACTIVAR", "id": self.item.pk, "version": 2})
        self.login(self.admin)
        url = reverse("cargas:detalle", args=[carga.pk])
        response = self.client.get(url)
        self.assertContains(response, "Reactivar (anulada)", count=1)
        self.assertContains(response, "Esta carga reactivará 1 calificación anulada")
        self.client.post(reverse("cargas:confirmar", args=[carga.pk]))
        carga.refresh_from_db()
        self.assert_totales(carga, creadas=1, actualizadas=1)
        self.item.refresh_from_db()
        self.assertEqual((self.item.estado, self.item.version), ("VIGENTE", 3))
        log = LogOperacion.objects.get(carga=carga, fila_carga=2)
        self.assertEqual((log.operacion, log.usuario_id), ("ACTUALIZA_CSV", self.admin.pk))
        self.assertEqual((log.antes["estado"], log.despues["estado"]), ("ANULADA", "VIGENTE"))
        self.assertNotContains(self.client.get(url), "Esta carga reactivará")

    def test_admin_cannot_reactivate_without_having_seen_the_warning(self):
        carga = self.preparar(fila_csv(**CAMBIO), request=self.request_admin)
        self.anular()
        carga = confirmar_carga(self.request_admin, carga.pk)
        self.assert_totales(carga, rechazadas=1)
        self.assertIn("previsualización no lo indicaba", self.informe(carga)["resultados"]["2"]["errores"][0]["motivo"])
        self.assert_sigue_anulada(carga)

    def test_loads_prepared_before_the_rule_open_but_do_not_reactivate(self):
        self.anular()
        for request, user in ((self.request, self.op), (self.request_admin, self.admin)):
            with self.subTest(rol=user.rol):
                carga = self.preparar(fila_csv(**CAMBIO), request=self.request_admin)
                Carga.objects.filter(pk=carga.pk).update(usuario=user)
                self.informe_anterior(carga)
                self.login(user)
                self.assertContains(self.client.get(reverse("cargas:detalle", args=[carga.pk])), "Actualizar")
                self.assertEqual(self.client.get(reverse("cargas:fila", args=[carga.pk, 2])).status_code, 200)
                carga = confirmar_carga(request, carga.pk)
                self.assert_totales(carga, rechazadas=1)
                self.assert_sigue_anulada(carga)

    def test_confirmed_load_links_to_history_when_the_record_was_annulled(self):
        self.login(self.op)
        url = reverse("cargas:detalle", args=[self.origen.pk])
        self.assertContains(self.client.get(url), 'href="'+reverse("calificaciones:detalle", args=[self.item.pk])+'"')
        self.anular()
        response = self.client.get(url)
        historial = reverse("calificaciones:historial", args=[self.item.pk])
        self.assertContains(response, f'href="{historial}"')
        self.assertNotContains(response, 'href="'+reverse("calificaciones:detalle", args=[self.item.pk])+'"')
        self.assertEqual(self.client.get(historial).status_code, 200)

    def test_load_list_names_the_active_corredor_only_for_admin(self):
        self.login(self.admin)
        self.assertContains(self.client.get(reverse("cargas:listado")), f"Cargas CSV de {self.a.nombre}</h1>")
        self.login(self.op)
        self.assertContains(self.client.get(reverse("cargas:listado")), "Cargas CSV de mi corredor</h1>")
