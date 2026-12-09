from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.http import Http404

from auditoria.models import LogInmutableError, LogOperacion, Operacion
from calificaciones import services
from calificaciones.models import Calificacion, Estado, Origen
from tests.base import DATOS, ConDatos


class IngresoTests(ConDatos):
    def test_ingreso_crea_local_con_secuencia_manual_y_log(self):
        calificacion = services.ingresar(self.operador_a, DATOS, self.valores())
        self.assertEqual(calificacion.corredor, self.corredor_a)
        self.assertEqual(calificacion.origen, Origen.MANUAL)
        self.assertGreater(calificacion.secuencia, 10000)
        log = LogOperacion.objects.get(calificacion=calificacion)
        self.assertEqual(log.operacion, Operacion.INGRESO)
        self.assertIsNone(log.valores_anteriores)
        self.assertEqual(log.valores_nuevos["factores"]["8"], "0.60000000")

    def test_segundo_ingreso_misma_llave_toma_otra_secuencia(self):
        primera = services.ingresar(self.operador_a, DATOS, self.valores())
        segunda = services.ingresar(self.operador_a, DATOS, self.valores())
        self.assertEqual(segunda.secuencia, primera.secuencia + 1)

    def test_suma_excedida_no_guarda_nada(self):
        with self.assertRaises(services.DatosInvalidos):
            services.ingresar(self.operador_a, DATOS, self.valores(f19=Decimal("0.40000001")))
        self.assertFalse(Calificacion.objects.filter(corredor=self.corredor_a).exists())

    def test_si_falla_el_log_no_se_confirma_el_cambio(self):
        # RN08 / HU11 esc. 4.
        with patch("calificaciones.services.registrar", side_effect=RuntimeError("log caído")):
            with self.assertRaises(RuntimeError):
                services.ingresar(self.operador_a, DATOS, self.valores())
        self.assertFalse(Calificacion.objects.filter(corredor=self.corredor_a).exists())

    def test_revision_y_admin_no_ingresan(self):
        for usuario in (self.revision_a, self.auditor):
            with self.subTest(usuario=usuario.username), self.assertRaises(PermissionDenied):
                services.ingresar(usuario, DATOS, self.valores())


class AislamientoTests(ConDatos):
    """PS-01 (OWASP A01): un corredor no ve ni altera datos de otro."""

    def setUp(self):
        self.de_a = services.ingresar(self.operador_a, DATOS, self.valores())
        self.de_b = services.ingresar(self.operador_b, DATOS, self.valores())

    def test_grilla_excluye_otro_corredor(self):
        ids = set(services.buscar(self.revision_a).values_list("pk", flat=True))
        self.assertIn(self.de_a.pk, ids)
        self.assertNotIn(self.de_b.pk, ids)

    def test_detalle_modificacion_y_anulacion_de_otro_corredor_se_deniegan(self):
        with self.assertRaises(Http404):
            services.obtener_visible(self.revision_a, self.de_b.pk)
        with self.assertRaises(Http404):
            services.modificar(self.revision_a, self.de_b.pk, self.de_b.version, {"descripcion": "x"}, self.valores())
        with self.assertRaises(Http404):
            services.anular(self.revision_a, self.de_b.pk, self.de_b.version)
        self.de_b.refresh_from_db()
        self.assertEqual(self.de_b.descripcion, DATOS["descripcion"])
        self.assertEqual(self.de_b.estado, Estado.VIGENTE)
        self.assertEqual(LogOperacion.objects.filter(calificacion=self.de_b).count(), 1)

    def test_log_de_revision_solo_su_corredor_y_admin_ve_todo(self):
        from auditoria.services import log_visible_para

        corredores_a = set(log_visible_para(self.revision_a).values_list("corredor_id", flat=True))
        self.assertEqual(corredores_a, {self.corredor_a.pk})
        self.assertEqual(log_visible_para(self.auditor).count(), 2)
        self.assertEqual(log_visible_para(self.operador_a).count(), 0)


class PrevalenciaTests(ConDatos):
    """RN03/RN04, HU05 esc. 5, HU06 esc. 3, HU10 esc. 3."""

    def test_modificar_bolsa_crea_local_y_bolsa_queda_intacta(self):
        local = services.modificar(
            self.revision_a, self.bolsa.pk, self.bolsa.version, {"descripcion": "Corregida"}, self.valores()
        )
        self.assertNotEqual(local.pk, self.bolsa.pk)
        self.assertEqual(local.corredor, self.corredor_a)
        self.assertEqual(local.secuencia, self.bolsa.secuencia)
        self.bolsa.refresh_from_db()
        self.assertEqual(self.bolsa.descripcion, DATOS["descripcion"])
        visibles_a = list(services.buscar(self.revision_a))
        self.assertIn(local, visibles_a)
        self.assertNotIn(self.bolsa, visibles_a)
        # El otro corredor sigue viendo la de Bolsa.
        self.assertIn(self.bolsa, list(services.buscar(self.revision_b)))

    def test_anular_local_devuelve_vigencia_a_bolsa(self):
        local = services.modificar(self.revision_a, self.bolsa.pk, 1, {"descripcion": "Corregida"}, self.valores())
        resultado = services.anular(self.revision_a, local.pk, local.version)
        self.assertTrue(resultado.vuelve_bolsa)
        self.assertIn(self.bolsa, list(services.buscar(self.revision_a)))
        log = LogOperacion.objects.filter(calificacion=local, operacion=Operacion.ANULACION).get()
        self.assertEqual(log.valores_nuevos["estado"], "ANULADA")

    def test_volver_a_modificar_bolsa_reactiva_la_local_anulada(self):
        local = services.modificar(self.revision_a, self.bolsa.pk, 1, {"descripcion": "v1"}, self.valores())
        services.anular(self.revision_a, local.pk, local.version)
        otra = services.modificar(self.revision_a, self.bolsa.pk, 1, {"descripcion": "v2"}, self.valores())
        self.assertEqual(otra.pk, local.pk)
        self.assertEqual(otra.estado, Estado.VIGENTE)
        self.assertEqual(otra.descripcion, "v2")

    def test_bolsa_no_se_puede_anular(self):
        with self.assertRaises(PermissionDenied):
            services.anular(self.revision_a, self.bolsa.pk, self.bolsa.version)


class ConcurrenciaTests(ConDatos):
    def test_version_desactualizada_se_rechaza(self):
        local = services.ingresar(self.operador_a, DATOS, self.valores())
        services.modificar(self.revision_a, local.pk, local.version, {"descripcion": "primero"}, self.valores())
        with self.assertRaises(services.ConflictoVersion):
            services.modificar(self.revision_a, local.pk, local.version, {"descripcion": "segundo"}, self.valores())
        local.refresh_from_db()
        self.assertEqual(local.descripcion, "primero")


class LogInmutableTests(ConDatos):
    def test_log_no_se_modifica_ni_elimina(self):
        services.ingresar(self.operador_a, DATOS, self.valores())
        registro = LogOperacion.objects.get()
        registro.operacion = Operacion.ANULACION
        with self.assertRaises(LogInmutableError):
            registro.save()
        with self.assertRaises(LogInmutableError):
            registro.delete()
