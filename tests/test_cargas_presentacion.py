from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from cargas.models import Carga
from cargas.views import _filas


def fila(numero, *, accion=None, errores=()):
    return {"fila": numero, "validacion": "VALIDA" if accion else "RECHAZADA", "errores": list(errores),
            "esperado": {"id": 7, "version": 2, "accion": accion} if accion else None}


def log(numero, operacion, estado="VIGENTE"):
    return SimpleNamespace(fila_carga=numero, operacion=operacion, calificacion_id=7,
                           calificacion=SimpleNamespace(estado=estado))


class FilasVisiblesTests(SimpleTestCase):
    def filas(self, filas, *, resultados=None, logs=(), estado="LISTA"):
        doc = {"validacion": {"filas": filas}, "resultados": resultados or {}}
        with patch("cargas.views.filtrar_por_corredor", return_value=list(logs)):
            return _filas(None, Carga(estado=estado), doc)

    def test_states_and_actions_use_plain_text(self):
        visibles = self.filas([fila(2, accion="CREAR"), fila(3, accion="ACTUALIZAR"), fila(4, accion="REACTIVAR"), fila(5)])
        self.assertEqual([item["estado_texto"] for item in visibles], ["Válida", "Válida", "Válida", "Rechazada"])
        self.assertEqual([item["accion_texto"] for item in visibles], ["Crear", "Actualizar", "Reactivar (anulada)", ""])
        self.assertEqual([item["fila"] for item in visibles if item["por_reactivar"]], [4])

    def test_reports_saved_before_the_change_hide_internal_field_names(self):
        resultados = {"3": {"estado": "RECHAZADA", "errores": [{"campo": "confirmacion", "motivo": "Cambió."}]}}
        visibles = self.filas([fila(2, errores=[{"campo": "__all__", "motivo": "Suma."}]), fila(3, accion="ACTUALIZAR")],
                              resultados=resultados)
        self.assertEqual([item["errores_visibles"][0]["campo"] for item in visibles], ["fila", "confirmación"])

    def test_confirmed_rows_tell_whether_the_record_was_annulled_later(self):
        visibles = self.filas([fila(2, accion="CREAR"), fila(3, accion="REACTIVAR")], estado="COMPLETADA",
                              logs=[log(2, "ALTA_CSV", "ANULADA"), log(3, "ACTUALIZA_CSV")])
        self.assertEqual([item["estado_texto"] for item in visibles], ["Creada", "Actualizada"])
        self.assertEqual([item["calificacion_anulada"] for item in visibles], [True, False])
        self.assertFalse(any(item["por_reactivar"] for item in visibles))
