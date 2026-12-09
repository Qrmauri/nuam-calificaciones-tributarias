from decimal import Decimal
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from auditoria.models import LogOperacion
from cargas import csv_factores, services
from cargas.models import Carga
from cargas.repositories.mongo import InformeCargaEnMemoria
from calificaciones.models import Calificacion, Origen
from tests.base import ConDatos

ENCABEZADO = ";".join(csv_factores.COLUMNAS)


def fila(instrumento="SIM-A", f8="0,60", f19="0,40", secuencia="1", fecha="12-11-2026", **cambios):
    basicos = {
        "Ejercicio": "2026", "Mercado": "ACC", "Instrumento": instrumento, "Fecha": fecha,
        "Secuencia": secuencia, "Numero_dividendo": "0", "Tipo_sociedad": "A",
        "Valor_historico": "100", "Descripcion": f"Dividendo {instrumento}",
    }
    basicos.update(cambios)
    factores = ["0"] * 26 + [""] * 4
    factores[0], factores[11] = f8, f19
    return ";".join([basicos[c] for c in csv_factores.COLUMNAS_BASICAS] + factores)


def archivo(*filas, encabezado=ENCABEZADO):
    return SimpleUploadedFile("factores.csv", "\n".join([encabezado, *filas]).encode("utf-8"))


class ConRepositorio(ConDatos):
    def setUp(self):
        self.repo = InformeCargaEnMemoria()
        parche = patch("cargas.services.repositorio", return_value=self.repo)
        parche.start()
        self.addCleanup(parche.stop)


class PF01CargaValidaTests(ConRepositorio):
    """PF-01: previsualización, alta, actualización por llave y reintento sin duplicar."""

    def test_flujo_completo(self):
        # SIM-B ya tiene versión local del corredor A.
        services.previsualizar(self.operador_a, archivo(fila("SIM-B", f8="0,1", f19="0,1")))
        services.confirmar(self.operador_a, Carga.objects.get().pk)
        contenido = archivo(fila("SIM-A"), fila("SIM-B"))

        carga, repetida = services.previsualizar(self.operador_a, contenido)
        self.assertFalse(repetida)
        self.assertEqual((carga.leidas, carga.a_crear, carga.a_actualizar, carga.rechazadas), (2, 1, 1, 0))
        self.assertFalse(Calificacion.objects.filter(instrumento="SIM-A").exists())  # nada antes de confirmar

        carga = services.confirmar(self.operador_a, carga.pk)
        self.assertEqual((carga.creadas, carga.actualizadas, carga.rechazadas, carga.fallidas), (1, 1, 0, 0))
        for instrumento in ("SIM-A", "SIM-B"):
            local = Calificacion.objects.get(instrumento=instrumento, corredor=self.corredor_a)
            self.assertEqual(local.origen, Origen.ARCHIVO)
        self.assertEqual(LogOperacion.objects.filter(carga=carga).count(), 2)

        contenido.seek(0)
        reintento, repetida = services.previsualizar(self.operador_a, contenido)
        self.assertTrue(repetida)
        services.confirmar(self.operador_a, reintento.pk)
        self.assertEqual(Calificacion.objects.filter(instrumento="SIM-A", corredor=self.corredor_a).count(), 1)

    def test_doble_confirmacion_no_procesa_dos_veces(self):
        carga, _ = services.previsualizar(self.operador_a, archivo(fila()))
        services.confirmar(self.operador_a, carga.pk)
        services.confirmar(self.operador_a, carga.pk)
        self.assertEqual(LogOperacion.objects.filter(carga=carga).count(), 1)

    def test_fila_de_bolsa_crea_version_local_sin_tocar_bolsa(self):
        carga, _ = services.previsualizar(self.operador_a, archivo(fila("BOLSA-1", f8="0,2")))
        self.assertEqual(carga.a_crear, 1)
        services.confirmar(self.operador_a, carga.pk)
        self.bolsa.refresh_from_db()
        self.assertEqual(self.bolsa.valores.get(factor_id=8).valor, Decimal("0.6"))
        self.assertTrue(Calificacion.objects.filter(instrumento="BOLSA-1", corredor=self.corredor_a).exists())


class PF02CsvInvalidoTests(ConRepositorio):
    """PF-02: suma excedida, factor faltante, procesamiento parcial y encabezado ausente."""

    def test_archivo_mixto(self):
        contenido = archivo(
            fila("SIM-1", f19="0,40000001"),
            fila("SIM-2", f8=""),
            fila("SIM-3"),
        )
        carga, _ = services.previsualizar(self.operador_a, contenido)
        informe = self.repo.obtener(carga.pk, self.corredor_a.pk)
        por_fila = {f["fila"]: f for f in informe["filas"]}
        self.assertIn("1.00000001", por_fila[2]["errores"][0]["motivo"])
        self.assertEqual(por_fila[3]["errores"][0]["motivo"], "Es obligatorio.")
        self.assertEqual(por_fila[4]["estado"], "VALIDA")
        carga = services.confirmar(self.operador_a, carga.pk)
        self.assertEqual((carga.leidas, carga.creadas, carga.actualizadas, carga.rechazadas, carga.fallidas), (3, 1, 0, 2, 0))
        self.assertEqual(list(Calificacion.objects.filter(corredor=self.corredor_a).values_list("instrumento", flat=True)), ["SIM-3"])
        reporte = services.reporte_rechazos(informe)
        self.assertIn("2;Factores 8 a 19;", reporte)

    def test_encabezado_ausente_se_rechaza_sin_crear_carga(self):
        encabezado = ENCABEZADO.replace("Factor_08;", "")
        with self.assertRaisesMessage(csv_factores.ArchivoInvalido, "faltan Factor_08"):
            services.previsualizar(self.operador_a, archivo(fila(), encabezado=encabezado))
        self.assertFalse(Carga.objects.exists())

    def test_fecha_inexistente_y_duplicado_en_archivo(self):
        carga, _ = services.previsualizar(
            self.operador_a, archivo(fila("SIM-X", fecha="31-02-2025"), fila("SIM-Y"), fila("SIM-Y"))
        )
        filas = self.repo.obtener(carga.pk, self.corredor_a.pk)["filas"]
        self.assertIn("fecha real", filas[0]["errores"][0]["motivo"])
        self.assertEqual(filas[1]["estado"], "VALIDA")
        self.assertIn("se admitió la fila 3", filas[2]["errores"][0]["motivo"])

    def test_texto_en_factor_se_rechaza_ps02(self):
        carga, _ = services.previsualizar(self.operador_a, archivo(fila("SIM-Z", f8="ABC")))
        error = self.repo.obtener(carga.pk, self.corredor_a.pk)["filas"][0]["errores"][0]
        self.assertEqual((error["campo"], error["motivo"]), ("Factor_08", "Debe ser numérico."))


class CargaSeguridadTests(ConRepositorio):
    def test_otro_corredor_no_ve_ni_confirma_la_carga(self):
        carga, _ = services.previsualizar(self.operador_a, archivo(fila()))
        self.client.force_login(self.operador_b)
        self.assertEqual(self.client.get(reverse("cargas:previsualizacion", args=[carga.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("cargas:confirmar", args=[carga.pk])).status_code, 404)
        self.assertIsNone(self.repo.obtener(carga.pk, self.corredor_b.pk))

    def test_revision_no_carga(self):
        self.client.force_login(self.revision_a)
        self.assertEqual(self.client.get(reverse("cargas:subir")).status_code, 403)

    def test_mongo_caido_no_deja_cabecera(self):
        with patch.object(self.repo, "guardar", side_effect=ConnectionError("mongo caído")):
            with self.assertRaises(services.InformeNoDisponible):
                services.previsualizar(self.operador_a, archivo(fila()))
        self.assertFalse(Carga.objects.exists())

    def test_cancelar_descarta_sin_tocar_calificaciones(self):
        carga, _ = services.previsualizar(self.operador_a, archivo(fila()))
        services.cancelar(self.operador_a, carga.pk)
        carga.refresh_from_db()
        self.assertEqual(carga.estado, Carga.Estado.CANCELADA)
        self.assertIsNone(self.repo.obtener(carga.pk, self.corredor_a.pk))
        self.assertFalse(Calificacion.objects.filter(corredor=self.corredor_a).exists())


class PantallasCargaTests(ConRepositorio):
    def test_subir_previsualizar_y_grabar_por_pantalla(self):
        self.client.force_login(self.operador_a)
        respuesta = self.client.post(reverse("cargas:subir"), {"archivo": archivo(fila())})
        carga = Carga.objects.get()
        self.assertRedirects(respuesta, reverse("cargas:previsualizacion", args=[carga.pk]))
        pagina = self.client.get(respuesta.url)
        self.assertContains(pagina, "Se crearán 1")
        self.client.post(reverse("cargas:confirmar", args=[carga.pk]))
        self.assertContains(self.client.get(respuesta.url), "Creadas 1")

    def test_plantilla_descargable_es_valida(self):
        self.client.force_login(self.operador_a)
        contenido = self.client.get(reverse("cargas:plantilla")).content
        filas = csv_factores.leer(contenido)
        self.assertEqual(filas[0]["estado"], "VALIDA")
