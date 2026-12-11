from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.bolsa import crear_fuente_demo
from calificaciones.models import Calificacion
from catalogo.models import Factor
from oracle_tests.test_changes import ChangesFixture


class CatalogoBolsaTests(ChangesFixture, TestCase):
    def login(self, user=None):
        user = user or self.admin
        self.client.force_login(user)
        session = self.client.session
        session["corredor_id"] = user.corredor_id
        session.save()

    def test_catalogo_admin_edit_is_audited_versioned_and_does_not_enable_pending_factors(self):
        self.login()
        self.assertEqual(Factor.objects.count(), 30)
        url = reverse("catalogo:editar", args=[34])
        token = self.client.get(url).context["form"]["token"].value()
        response = self.client.post(url, {"token": token, "concepto": "Nombre provisional <QA>"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(LogOperacion.objects.get().entidad, "CATALOGO")
        self.assertContains(self.client.get(reverse("catalogo:listado")), "Ingreso bloqueado")
        self.assertContains(self.client.get(reverse("catalogo:listado")), "&lt;QA&gt;")
        self.assertContains(self.client.post(url, {"token": token, "concepto": "Valor obsoleto"}), "registro cambió")

    def test_catalogo_audit_failure_reverts_label_and_other_roles_cannot_manage(self):
        self.login()
        item = Factor.objects.get(pk=8)
        url = reverse("catalogo:editar", args=[item.pk])
        token = self.client.get(url).context["form"]["token"].value()
        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=DatabaseError("simulado")):
            self.assertEqual(self.client.post(url, {"token": token, "concepto": "No guardar"}).status_code, 503)
        item.refresh_from_db()
        self.assertNotEqual(item.concepto, "No guardar")
        self.assertEqual(item.version, 1)
        self.assertFalse(LogOperacion.objects.exists())
        for user in (self.op, self.rev):
            self.login(user)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_source_demo_is_idempotent_global_audited_and_never_mutates_previous_data(self):
        source, created = crear_fuente_demo(self.admin, "SIM-A", "0.6", "0.4")
        self.assertTrue(created)
        again, created = crear_fuente_demo(self.admin, "SIM-A", "0.1", "0.9")
        self.assertFalse(created)
        self.assertEqual(again.pk, source.pk)
        self.assertEqual(source.factores.count(), 26)
        self.assertEqual(LogOperacion.objects.get().entidad, "BOLSA")
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("auditoria:detalle", args=[LogOperacion.objects.get().pk])).status_code, 200)
        with self.assertRaises(PermissionDenied):
            crear_fuente_demo(self.op, "SIM-B", "0.1", "0.2")

    def test_auditoria_filters_preserve_global_scope_and_ignore_foreign_corredor_for_reviewer(self):
        self.alta()
        crear_fuente_demo(self.admin, "SIM-A", "0.6", "0.4")
        self.login()
        response = self.client.get(reverse("auditoria:listado"), {"operacion": "ALTA_BOLSA"})
        self.assertEqual(response.context["pagina"].paginator.count, 1)
        self.assertIsNone(self.client.session["corredor_id"])
        self.login(self.rev)
        response = self.client.get(reverse("auditoria:listado"), {"corredor": self.b.pk})
        self.assertEqual(response.context["pagina"].paginator.count, 1)
        self.assertNotIn("corredor", response.context["form"].fields)

    def test_default_csv_manual_options_remain_compatible_with_pending_reports(self):
        from cargas.csv_format import validar_fila
        from tests.test_csv_format import fila_csv
        limpio, errores = validar_fila(fila_csv(), "FACTORES")
        self.assertFalse(errores)
        self.assertNotIn("aplicar_ajustes", limpio["datos"])
