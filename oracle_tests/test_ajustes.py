from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from auditoria.models import LogOperacion
from calificaciones.models import Calificacion
from oracle_tests.test_changes import ChangesFixture
from tests.test_ingreso_manual import datos_ingreso


class AjustesHttpTests(ChangesFixture, TestCase):
    def test_adjusted_amount_entry_persists_original_amounts_final_factors_and_audit(self):
        self.client.force_login(self.op)
        session = self.client.session
        session["corredor_id"] = self.a.pk
        session.save()
        response = self.client.post(reverse("calificaciones:nuevo"), datos_ingreso())
        token = response.context["token"]
        fields = {f"f{n}": format(response.context["form"].resultado.factores[n], "f") for n in range(8, 34)}
        response = self.client.post(reverse("calificaciones:ajustar-ingreso"), {**fields, "f8": "0.5", "f9": "0.5", "token": token})
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse("calificaciones:confirmar"), {"token": response.context["token"]})
        self.assertEqual(response.status_code, 302)
        item = Calificacion.objects.get()
        self.assertTrue(item.factores_editados)
        self.assertEqual(item.factores.get(numero=8).monto, Decimal(60))
        self.assertTrue(item.factores.get(numero=8).editado_manual)
        self.assertEqual(LogOperacion.objects.get().despues["factores"]["8"], "0.50000000")

    def test_invalid_adjustment_token_is_a_safe_error_and_cannot_write(self):
        self.client.force_login(self.op)
        session = self.client.session
        session["corredor_id"] = self.a.pk
        session.save()
        response = self.client.post(reverse("calificaciones:ajustar-ingreso"), {"token": "alterado"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Calificacion.objects.exists())
