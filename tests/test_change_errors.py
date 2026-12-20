"""Un error de conexión puede dejar incierto el resultado del COMMIT."""
from unittest.mock import patch

from django.contrib.messages import get_messages
from django.contrib.messages.storage.cookie import CookieStorage
from django.db import DatabaseError
from django.test import RequestFactory, SimpleTestCase

from calificaciones import change_views
from cuentas.models import Usuario


class ResultadoInciertoTests(SimpleTestCase):
    def test_database_errors_do_not_assert_rollback_or_expose_internal_details(self):
        for view, service in (
            (change_views.confirmar_modificacion, "confirmar_modificacion"),
            (change_views.anular, "confirmar_anulacion"),
            (change_views.reactivar, "confirmar_reactivacion"),
        ):
            with self.subTest(service=service):
                request = RequestFactory().post("/calificaciones/1/", {"token": "firmado"})
                request.user = Usuario(pk=1, username="revision", rol="REVISION", corredor_id=7)
                request.session = {"corredor_id": 7}
                request._messages = CookieStorage(request)
                with patch.object(change_views.changes, "_leer", return_value={"objetivo": {"id": 1}}), \
                     patch.object(change_views.changes, "obtener_propia"), \
                     patch.object(change_views.changes, service, side_effect=DatabaseError("DSN-privado")):
                    response = view(request, pk=1)
                self.assertEqual(response.status_code, 302)
                message = " ".join(str(item) for item in get_messages(request))
                self.assertIn("No pudimos confirmar el resultado", message)
                self.assertIn("Consulta el historial antes de volver a intentarlo", message)
                self.assertNotIn("revirtió", message)
                self.assertNotIn("DSN-privado", message)
