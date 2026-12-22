import copy

from django.test import SimpleTestCase

from auditoria.views import cambios_calificacion, mismo_valor


def snapshot(**campos):
    base = {"descripcion": "Dividendo", "instrumento": "PRUEBA-FICTICIA",
            "factor_actualizacion": "1", "valor_historico": 100}
    return {"campos": {**base, **campos}}


class DatosModificadosTests(SimpleTestCase):
    def campos_cambiados(self, antes, despues):
        return [fila["campo"] for fila in cambios_calificacion(antes, despues)]

    def test_mismo_numero_con_otro_formato_no_es_cambio(self):
        antes = snapshot(factor_actualizacion="1", valor_historico="100")
        despues = snapshot(factor_actualizacion="1.00000000", valor_historico=100)
        self.assertEqual(self.campos_cambiados(antes, despues), [])

    def test_numero_distinto_si_es_cambio(self):
        filas = cambios_calificacion(snapshot(), snapshot(factor_actualizacion="1.50000000", valor_historico=200))
        self.assertEqual([(f["campo"], f["antes"], f["despues"]) for f in filas], [
            ("Factor de actualización", "1", "1.50000000"), ("Valor histórico", 100, 200)])

    def test_textos_se_siguen_comparando_como_texto(self):
        antes = snapshot(descripcion="1", instrumento="ABC")
        despues = snapshot(descripcion="1.0", instrumento="ABC ")
        self.assertEqual(self.campos_cambiados(antes, despues), ["Descripción", "Instrumento"])

    def test_vacio_y_cero_son_distintos(self):
        self.assertFalse(mismo_valor("factor_actualizacion", "", "0"))
        self.assertFalse(mismo_valor("factor_actualizacion", None, "0"))
        self.assertFalse(mismo_valor("valor_historico", None, 0))
        self.assertTrue(mismo_valor("factor_actualizacion", None, None))
        self.assertEqual(self.campos_cambiados(snapshot(factor_actualizacion=""), snapshot(factor_actualizacion="0")),
                         ["Factor de actualización"])

    def test_cadena_vacia_y_nulo_son_el_mismo_sin_valor(self):
        # Oracle devuelve "" al leer un texto nulo; en memoria el mismo campo queda en None.
        for campo in ("tipo_sociedad", "factor_actualizacion", "valor_historico"):
            self.assertTrue(mismo_valor(campo, "", None), campo)
            self.assertTrue(mismo_valor(campo, None, ""), campo)
        self.assertEqual(self.campos_cambiados(snapshot(tipo_sociedad=""), snapshot(tipo_sociedad=None)), [])
        self.assertEqual(self.campos_cambiados(snapshot(tipo_sociedad=None), snapshot(tipo_sociedad="")), [])
        self.assertEqual(self.campos_cambiados(snapshot(), snapshot(tipo_sociedad=None)), [])

    def test_de_sin_valor_a_un_valor_y_al_reves_es_cambio(self):
        for vacio in ("", None):
            for antes, despues in ((vacio, "A"), ("A", vacio)):
                filas = cambios_calificacion(snapshot(tipo_sociedad=antes), snapshot(tipo_sociedad=despues))
                self.assertEqual([(f["campo"], f["antes"], f["despues"]) for f in filas],
                                 [("Tipo de sociedad", antes, despues)])

    def test_cero_y_falso_no_son_vacios(self):
        for valor in (0, "0", False):
            for vacio in ("", None):
                for campo in ("tipo_sociedad", "valor_historico", "acogido_isfut"):
                    self.assertFalse(mismo_valor(campo, valor, vacio), (campo, valor, vacio))
                    self.assertFalse(mismo_valor(campo, vacio, valor), (campo, vacio, valor))

    def test_valor_no_convertible_se_compara_como_texto_sin_error(self):
        self.assertFalse(mismo_valor("factor_actualizacion", "abc", "1"))
        self.assertTrue(mismo_valor("factor_actualizacion", "abc", "abc"))
        self.assertTrue(mismo_valor("valor_historico", "NaN", "NaN"))
        self.assertFalse(mismo_valor("valor_historico", [1], "1"))

    def test_sin_estado_anterior_no_hay_cambios_y_no_se_modifican_los_snapshots(self):
        antes, despues = snapshot(factor_actualizacion="1"), snapshot(factor_actualizacion="1.00000000")
        copia_antes, copia_despues = copy.deepcopy(antes), copy.deepcopy(despues)
        cambios_calificacion(antes, despues)
        self.assertEqual((antes, despues), (copia_antes, copia_despues))
        self.assertEqual(cambios_calificacion({}, despues), [])
