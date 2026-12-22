"""Fecha de pago posterior a hoy: se rechaza al confirmar; lo ya guardado se puede seguir gestionando."""
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from calificaciones.changes import (confirmar_anulacion, confirmar_modificacion, confirmar_reactivacion,
                                    preparar_formulario)
from calificaciones.forms import MENSAJE_FECHA_FUTURA, IngresoManualForm
from calificaciones.models import Calificacion
from calificaciones.services import confirmar_ingreso, preparar_ingreso
from cargas.processing import confirmar_carga
from oracle_tests.test_cargas import CargasFixtureMixin
from oracle_tests.test_changes import ChangesFixture
from tests.test_csv_format import fila_csv
from tests.test_ingreso_manual import datos_ingreso


def como_si_hoy_fuera(dia):
    return patch("django.utils.timezone.localdate", return_value=dia)


class FechaPagoManualTests(ChangesFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.futura = timezone.localdate() + timedelta(days=30)

    def previsualizar_con_fecha_futura(self):
        with como_si_hoy_fuera(self.futura):
            return preparar_ingreso(self.request(self.op),
                                    IngresoManualForm(datos_ingreso(fecha_pago=self.futura.isoformat())))

    def test_confirmar_vuelve_a_validar_la_fecha(self):
        token = self.previsualizar_con_fecha_futura()
        with self.assertRaisesMessage(ValidationError, MENSAJE_FECHA_FUTURA):
            confirmar_ingreso(self.request(self.op), token)
        self.assertFalse(Calificacion.objects.exists())

    def test_registro_guardado_con_fecha_futura_se_modifica_anula_y_reactiva(self):
        token = self.previsualizar_con_fecha_futura()
        with como_si_hoy_fuera(self.futura):
            item, _ = confirmar_ingreso(self.request(self.op), token)
        self.client.force_login(self.rev)
        sesion = self.client.session
        sesion["corredor_id"] = self.a.pk
        sesion.save()
        url = reverse("calificaciones:modificar", args=[item.pk])
        pagina = self.client.get(url)
        campos = {nombre: campo.value() for nombre, campo in
                  ((n, pagina.context["form"][n]) for n in pagina.context["form"].fields)}
        campos = {n: v for n, v in campos.items() if v not in (None, False)}
        campos.update(descripcion="Cambio con fecha futura guardada", token_base=pagina.context["token_base"])
        previa = self.client.post(url, campos)
        self.assertTemplateUsed(previa, "calificaciones/previa_cambio.html")
        item, hecho = confirmar_modificacion(self.request(), previa.context["token"])
        self.assertTrue(hecho)
        self.assertEqual((item.fecha_pago, item.descripcion), (self.futura, "Cambio con fecha futura guardada"))
        item, _ = confirmar_anulacion(self.request(), preparar_formulario(self.request(), item.pk, "ANULAR"))
        self.assertEqual(item.estado, "ANULADA")
        item, _ = confirmar_reactivacion(self.request(), preparar_formulario(self.request(), item.pk, "REACTIVAR"))
        self.assertEqual((item.estado, item.fecha_pago), ("VIGENTE", self.futura))


class FechaPagoCargaTests(CargasFixtureMixin, TestCase):
    def test_confirmar_la_carga_vuelve_a_validar_la_fecha(self):
        futura = timezone.localdate() + timedelta(days=30)
        with como_si_hoy_fuera(futura):
            carga = self.preparar(fila_csv(fecha_pago=futura.strftime("%d-%m-%Y")))
        self.assertEqual((carga.total_validas, carga.total_rechazadas), (1, 0))
        carga = confirmar_carga(self.request, carga.pk)
        self.assertEqual((carga.total_creadas, carga.total_rechazadas), (0, 1))
        self.assertFalse(Calificacion.objects.exists())
