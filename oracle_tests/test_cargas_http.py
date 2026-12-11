import csv
import io
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from pymongo.errors import ServerSelectionTimeoutError

from auditoria.models import LogOperacion
from calificaciones.models import Calificacion
from cargas.csv_format import MAX_BYTES, encabezados
from cargas.models import Carga
from cargas.processing import confirmar_carga
from cargas.repositories.mongo import MongoValidationReportRepository
from cuentas.models import Usuario
from oracle_tests.test_cargas import CargasFixtureMixin
from tests.test_csv_format import archivo_csv, fila_csv


class OracleMongoCargasHttpTests(CargasFixtureMixin, TestCase):
    def login(self, user=None, client=None):
        client, user = client or self.client, user or self.op
        client.force_login(user)
        session = client.session
        session["corredor_id"] = user.corredor_id
        session.save()
        return client

    def test_upload_preview_details_and_confirmation_render_actual_mode_and_factors(self):
        self.login()
        response = self.client.get(reverse("cargas:nueva"))
        self.assertContains(response, 'enctype="multipart/form-data"')
        file = SimpleUploadedFile("ficticio.csv", archivo_csv(fila_csv(descripcion="Pago O'Connor <script>QA</script>")), content_type="text/csv")
        response = self.client.post(reverse("cargas:nueva"), {"tipo": "FACTORES", "archivo": file, "corredor_id": self.b.pk})
        carga = Carga.objects.get()
        self.assertRedirects(response, reverse("cargas:detalle", args=[carga.pk]))
        self.assertEqual(carga.corredor_id, self.a.pk)
        self.assertFalse(Calificacion.objects.exists())
        response = self.client.get(reverse("cargas:fila", args=[carga.pk, 2]))
        self.assertContains(response, "0.60000000")
        self.assertContains(response, "&lt;script&gt;QA&lt;/script&gt;")
        self.assertNotContains(response, "<script>QA</script>")
        response = self.client.post(reverse("cargas:confirmar", args=[carga.pk]), {"corredor_id": self.b.pk})
        self.assertRedirects(response, reverse("cargas:detalle", args=[carga.pk]))
        self.assertEqual(LogOperacion.objects.get().operacion, "ALTA_CSV")

    def test_foreign_corredor_cannot_read_any_load_page_or_download(self):
        carga = self.preparar()
        self.login(self.otro)
        for name, args in (("detalle", [carga.pk]), ("fila", [carga.pk, 2]), ("rechazos", [carga.pk])):
            self.assertEqual(self.client.get(reverse("cargas:"+name, args=args)).status_code, 404)
        self.assertEqual(self.client.post(reverse("cargas:confirmar", args=[carga.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("cargas:listado")), "ficticio.csv")

    def test_reviewer_and_other_operator_can_read_local_report_but_cannot_confirm_it(self):
        carga = self.preparar()
        for user in (self.revision, self.op2):
            self.login(user)
            response = self.client.get(reverse("cargas:detalle", args=[carga.pk]))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, "Confirmar filas válidas")
            self.assertEqual(self.client.post(reverse("cargas:confirmar", args=[carga.pk])).status_code, 403)
        self.login(self.revision)
        self.assertEqual(self.client.get(reverse("cargas:nueva")).status_code, 403)

    def test_admin_can_audit_globally_and_load_screen_requires_session_selection(self):
        carga = confirmar_carga(self.request, self.preparar().pk)
        change = confirmar_carga(self.request, self.preparar(fila_csv(f8="0.5", f9="0.5")).pk)
        admin = Usuario.objects.create_user(username="csv_admin", rol="ADMIN")
        self.login(admin)
        self.assertEqual(self.client.get(reverse("cargas:listado")).status_code, 302)
        log = LogOperacion.objects.get(carga=change)
        response = self.client.get(reverse("auditoria:detalle", args=[log.pk]))
        self.assertContains(response, "Actualización por archivo")
        self.assertContains(response, "0.60000000")
        self.assertContains(response, "0.50000000")
        self.assertContains(response, str(change.pk))
        self.assertNotContains(response, 'href="'+reverse("cargas:detalle", args=[change.pk])+'"')

    def test_templates_and_rejection_download_have_fixed_headers_and_neutralize_formulas(self):
        self.login()
        response = self.client.get(reverse("cargas:plantilla", args=["MONTOS"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode("utf-8-sig").strip(), ";".join(encabezados("MONTOS")))
        self.assertIn("attachment", response["Content-Disposition"])
        carga = self.preparar(fila_csv(instrumento="="+"A"*60))
        response = self.client.get(reverse("cargas:rechazos", args=[carga.pk]))
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
        self.assertTrue(next(row for row in rows if row["campo"] == "instrumento")["valor"].startswith("'="))

    def test_csrf_and_get_methods_cannot_confirm_or_cancel(self):
        carga = self.preparar()
        client = self.login(client=Client(enforce_csrf_checks=True))
        for route in ("confirmar", "cancelar"):
            url = reverse("cargas:"+route, args=[carga.pk])
            self.assertEqual(client.post(url).status_code, 403)
            self.assertEqual(client.get(url).status_code, 405)
        self.assertFalse(LogOperacion.objects.exists())

    def test_invalid_headers_and_excessive_size_never_create_a_preview(self):
        self.login()
        for data in (b"encabezados;incorrectos\n", b"x"*(MAX_BYTES+1)):
            file = SimpleUploadedFile("ficticio.csv", data, content_type="text/csv")
            response = self.client.post(reverse("cargas:nueva"), {"tipo": "FACTORES", "archivo": file})
            self.assertContains(response, "No se pudo preparar la carga")
        self.assertFalse(Carga.objects.exists())
        self.assertFalse(Calificacion.objects.exists())

    def test_mongo_outage_still_shows_authoritative_oracle_header_and_disables_confirm(self):
        carga = self.preparar()
        self.login()
        with patch.object(MongoValidationReportRepository, "obtener", side_effect=ServerSelectionTimeoutError("no-mostrar-detalle-interno")):
            response = self.client.get(reverse("cargas:detalle", args=[carga.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "El informe no está disponible")
        self.assertContains(response, "Filas leídas")
        self.assertNotContains(response, "Confirmar filas válidas")
        self.assertNotContains(response, "no-mostrar-detalle-interno")

    def test_preview_paginates_rows_without_writing_califications(self):
        carga = self.preparar(*[fila_csv(instrumento=f"FICTICIO-{n}", secuencia=str(n)) for n in range(26)])
        self.login()
        response = self.client.get(reverse("cargas:detalle", args=[carga.pk]))
        self.assertEqual(len(response.context["pagina"].object_list), 25)
        response = self.client.get(reverse("cargas:detalle", args=[carga.pk]), {"page": 2})
        self.assertEqual(len(response.context["pagina"].object_list), 1)
        self.assertFalse(Calificacion.objects.exists())
