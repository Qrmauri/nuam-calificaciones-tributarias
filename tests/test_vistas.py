from django.urls import reverse

from auditoria.models import LogOperacion
from calificaciones.models import Calificacion
from tests.base import ConDatos


def post_calificacion(**cambios):
    datos = {
        "ejercicio": "2026", "mercado": "ACC", "instrumento": "SIM-V", "fecha_pago": "12-11-2026",
        "numero_dividendo": "0", "descripcion": "Dividendo", "tipo_sociedad": "A",
        "valor_historico": "100", "factor_actualizacion": "0", "metodo": "FACTORES", "accion": "grabar",
    }
    for n in range(8, 34):
        datos[f"factor_{n}"] = "0"
    datos["factor_8"] = "0,6"
    datos["factor_19"] = "0.4"
    datos.update(cambios)
    return datos


class AutenticacionTests(ConDatos):
    def test_sin_sesion_redirige_a_login(self):
        respuesta = self.client.get(reverse("calificaciones:consulta"))
        self.assertRedirects(respuesta, f"{reverse('login')}?next={reverse('calificaciones:consulta')}")

    def test_login_y_menu_segun_rol(self):
        self.assertTrue(self.client.login(username="operador_a", password="x"))
        respuesta = self.client.get(reverse("calificaciones:consulta"))
        self.assertContains(respuesta, "Ingresar calificación")
        self.assertNotContains(respuesta, "Registro de cambios")

    def test_admin_va_al_log_y_no_a_la_consulta(self):
        self.client.force_login(self.auditor)
        self.assertRedirects(self.client.get(reverse("inicio")), reverse("auditoria:log"))
        self.assertEqual(self.client.get(reverse("calificaciones:consulta")).status_code, 403)

    def test_operador_no_puede_modificar_por_url(self):
        self.client.force_login(self.operador_a)
        respuesta = self.client.get(reverse("calificaciones:modificar", args=[self.bolsa.pk]))
        self.assertEqual(respuesta.status_code, 403)


class FlujoTests(ConDatos):
    def test_ingreso_por_formulario_y_aparece_en_grilla(self):
        self.client.force_login(self.operador_a)
        respuesta = self.client.post(reverse("calificaciones:ingresar"), post_calificacion())
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(LogOperacion.objects.count(), 1)
        grilla = self.client.get(reverse("calificaciones:consulta"), {"buscar": "1"})
        self.assertContains(grilla, "SIM-V")
        self.assertContains(grilla, "BOLSA-1")

    def test_suma_excedida_bloquea_y_conserva_datos(self):
        # PF-02 paso 4.
        self.client.force_login(self.operador_a)
        respuesta = self.client.post(reverse("calificaciones:ingresar"), post_calificacion(factor_19="0.40000001"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "1.00000001")
        self.assertContains(respuesta, 'value="SIM-V"')
        self.assertFalse(Calificacion.objects.filter(instrumento="SIM-V").exists())

    def test_calcular_por_montos_muestra_factores_sin_grabar(self):
        self.client.force_login(self.operador_a)
        datos = post_calificacion(accion="calcular", metodo="MONTOS", monto_8="300", monto_9="100")
        for n in range(8, 34):
            datos[f"factor_{n}"] = ""
        respuesta = self.client.post(reverse("calificaciones:ingresar"), datos)
        self.assertContains(respuesta, 'value="0.75000000"')
        self.assertFalse(Calificacion.objects.filter(instrumento="SIM-V").exists())

    def test_sin_buscar_la_grilla_esta_vacia_y_sin_resultados_muestra_mensaje(self):
        self.client.force_login(self.operador_a)
        self.assertNotContains(self.client.get(reverse("calificaciones:consulta")), "BOLSA-1")
        respuesta = self.client.get(reverse("calificaciones:consulta"), {"buscar": "1", "mercado": "CFI"})
        self.assertContains(respuesta, "No se encontraron calificaciones")


class InyeccionTests(ConDatos):
    """PS-02 (OWASP A03): texto se guarda como dato y se muestra escapado."""

    def test_descripcion_con_html_y_comilla_se_escapa(self):
        self.client.force_login(self.operador_a)
        self.client.post(reverse("calificaciones:ingresar"), post_calificacion(descripcion="Pago O'Connor <QA>"))
        self.assertTrue(Calificacion.objects.filter(descripcion="Pago O'Connor <QA>").exists())
        grilla = self.client.get(reverse("calificaciones:consulta"), {"buscar": "1"})
        self.assertContains(grilla, "Pago O&#x27;Connor &lt;QA&gt;")
        self.assertNotContains(grilla, "<QA>")

    def test_factor_no_numerico_da_error_de_campo(self):
        self.client.force_login(self.operador_a)
        respuesta = self.client.post(reverse("calificaciones:ingresar"), post_calificacion(factor_10="ABC"))
        self.assertContains(respuesta, "Debe ser numérico.")
        self.assertEqual(Calificacion.objects.filter(instrumento="SIM-V").count(), 0)
