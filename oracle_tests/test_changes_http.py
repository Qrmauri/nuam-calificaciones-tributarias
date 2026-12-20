from unittest.mock import patch

from django.db import DatabaseError
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from auditoria.models import LogOperacion
from calificaciones.models import Calificacion
from calificaciones import changes
from oracle_tests.test_changes import ChangesFixture, fuente_bolsa
from tests.test_ingreso_manual import datos_ingreso


class CommitInciertoHttpTests(ChangesFixture, TransactionTestCase):
    def test_committed_change_with_lost_reply_does_not_claim_rollback(self):
        item = self.alta()
        self.client.force_login(self.rev)
        session = self.client.session
        session["corredor_id"] = self.a.pk
        session.save()
        token = self.preview(item, descripcion="Cambio confirmado antes de perder la respuesta")
        confirmar = changes.confirmar_modificacion

        def confirmar_sin_respuesta(*args, **kwargs):
            confirmar(*args, **kwargs)  # COMMIT real antes de simular la desconexión.
            raise DatabaseError("conexion-privada-no-mostrar")

        with patch.object(changes, "confirmar_modificacion", side_effect=confirmar_sin_respuesta):
            response = self.client.post(reverse("calificaciones:confirmar-modificacion", args=[item.pk]), {"token": token})
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.version, 2)
        self.assertEqual(LogOperacion.objects.filter(operacion="MODIFICA_MANUAL", calificacion=item).count(), 1)
        history = self.client.get(reverse("calificaciones:historial", args=[item.pk]))
        self.assertContains(history, "No pudimos confirmar el resultado")
        self.assertContains(history, "Consulta el historial antes de volver a intentarlo")
        self.assertNotContains(history, "El cambio se revirtió")
        self.assertNotContains(history, "conexion-privada-no-mostrar")


class ChangesHttpTests(ChangesFixture, TestCase):
    def login(self, user=None, corredor=None, client=None):
        client, user = client or self.client, user or self.rev
        client.force_login(user)
        session = client.session
        session["corredor_id"] = corredor if user.rol == "ADMIN" else user.corredor_id
        session.save()
        return client

    def preview_http(self, item, **changes):
        url = reverse("calificaciones:modificar", args=[item.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response = self.client.post(url, {**datos_ingreso("FACTORES"), "token_base": response.context["token_base"], **changes})
        self.assertContains(response, "Revisar modificación")
        return response.context["token"]

    def test_preview_confirm_annul_and_history_keep_immutable_key_and_escape_text(self):
        item = self.alta()
        self.login()
        token = self.preview_http(item, instrumento="OTRO-IGNORADO", corredor_id=self.b.pk,
            descripcion="Pago O'Connor <script>QA</script>")
        self.assertEqual(Calificacion.objects.get().version, 1)
        response = self.client.post(reverse("calificaciones:confirmar-modificacion", args=[item.pk]), {"token": token})
        self.assertRedirects(response, reverse("calificaciones:historial", args=[item.pk]))
        item.refresh_from_db()
        self.assertEqual((item.instrumento, item.corredor_id), ("PRUEBA-FICTICIA", self.a.pk))
        response = self.client.get(reverse("calificaciones:detalle", args=[item.pk]))
        self.assertContains(response, "&lt;script&gt;QA&lt;/script&gt;")
        self.assertNotContains(response, "<script>QA</script>")
        response = self.client.get(reverse("calificaciones:anular", args=[item.pk]))
        self.assertEqual(item.estado, "VIGENTE")
        response = self.client.post(reverse("calificaciones:anular", args=[item.pk]), {"token": response.context["token"]})
        self.assertRedirects(response, reverse("calificaciones:historial", args=[item.pk]))
        self.assertContains(self.client.get(response.url), "Anulada")
        self.assertEqual(Calificacion.objects.count(), 1)

    def test_operator_can_read_history_but_cannot_modify_or_annul(self):
        item = self.alta()
        self.login(self.op)
        self.assertContains(self.client.get(reverse("calificaciones:historial", args=[item.pk])), "Alta manual")
        for action in ("modificar", "anular"):
            self.assertEqual(self.client.get(reverse("calificaciones:"+action, args=[item.pk])).status_code, 403)
            self.assertEqual(self.client.post(reverse("calificaciones:"+action, args=[item.pk]), {}).status_code, 403)

    def test_other_corredor_cannot_read_history_or_open_edit_form(self):
        item = self.alta()
        self.login(self.rev_b)
        for action in ("historial", "modificar", "anular"):
            self.assertEqual(self.client.get(reverse("calificaciones:"+action, args=[item.pk])).status_code, 404)

    def test_bolsa_is_shared_but_overlay_and_history_are_tenant_scoped(self):
        source = fuente_bolsa()
        self.login()
        token = self.preview_http(source)
        self.client.post(reverse("calificaciones:confirmar-modificacion", args=[source.pk]), {"token": token})
        local = Calificacion.objects.get(corredor=self.a)
        self.assertEqual(local.origen, "CORREDOR")
        self.assertEqual(self.client.get(reverse("calificaciones:detalle", args=[source.pk])).status_code, 404)
        self.login(self.rev_b)
        self.assertEqual(self.client.get(reverse("calificaciones:detalle", args=[source.pk])).status_code, 200)
        self.assertNotContains(self.client.get(reverse("calificaciones:historial", args=[source.pk])), self.rev.username)
        self.assertEqual(self.client.get(reverse("calificaciones:anular", args=[source.pk])).status_code, 403)

    def test_admin_requires_selected_corredor_and_can_modify_and_annul_there(self):
        item = self.alta()
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("calificaciones:modificar", args=[item.pk])).status_code, 302)
        self.login(self.admin, self.a.pk)
        token = self.preview_http(item)
        self.assertEqual(self.client.post(reverse("calificaciones:confirmar-modificacion", args=[item.pk]), {"token": token}).status_code, 302)
        self.assertEqual(LogOperacion.objects.get(operacion="MODIFICA_MANUAL").usuario_id, self.admin.pk)

    def test_csrf_is_required_and_get_cannot_confirm_modification(self):
        item = self.alta()
        client = self.login(client=Client(enforce_csrf_checks=True))
        self.assertEqual(client.post(reverse("calificaciones:modificar", args=[item.pk]), {}).status_code, 403)
        self.assertEqual(client.post(reverse("calificaciones:anular", args=[item.pk]), {}).status_code, 403)
        self.assertEqual(client.get(reverse("calificaciones:confirmar-modificacion", args=[item.pk])).status_code, 405)
        self.assertEqual(LogOperacion.objects.count(), 1)

    def test_edit_form_names_the_operation_in_the_tab_title(self):
        item = self.alta()
        self.login()
        response = self.client.get(reverse("calificaciones:modificar", args=[item.pk]))
        self.assertContains(response, "<title>Modificar calificación · nuam</title>", html=True)

    def test_filters_include_origin_and_clean_can_empty_grid(self):
        self.alta()
        source = fuente_bolsa()
        self.login(self.op)
        response = self.client.get(reverse("calificaciones:listado"), {"origen": "SISTEMA"})
        self.assertContains(response, source.instrumento)
        self.assertNotContains(response, "PRUEBA-FICTICIA")
        response = self.client.get(reverse("calificaciones:listado"), {"limpiar": 1})
        self.assertEqual(response.context["pagina"].paginator.count, 0)
        self.assertContains(response, "Filtros limpios.")
        self.assertNotContains(response, "No hay calificaciones que coincidan")
        response = self.client.get(reverse("calificaciones:listado"), {"instrumento": "NO-EXISTE"})
        self.assertContains(response, "No hay calificaciones que coincidan")
