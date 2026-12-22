"""Revisión de entradas: largos, campos numéricos, fecha de pago, mensaje genérico de ingreso y atajos; sin base de datos."""
from datetime import date, timedelta
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from calificaciones.forms import MENSAJE_FECHA_FUTURA, FiltrosForm, IngresoManualForm
from cargas.csv_format import leer_csv
from config.validadores import (
    EnteroEstricto,
    digito_verificador_rut,
    solo_digitos,
    validar_rut,
)
from cuentas.forms import ERROR_INGRESO, IngresoForm
from cuentas.models import Corredor, Usuario
from tests.navegador import ligar_cliente


class ValidadoresTests(SimpleTestCase):
    def test_solo_digitos(self):
        for valor in ("0", "000123", "9" * 20):
            with self.subTest(valor=valor):
                solo_digitos(valor)
        for valor in ("", "12a", "-1", "1.5", "1,5", " 12", "12\n", "١٢"):
            with self.subTest(valor=valor), self.assertRaises(ValidationError):
                solo_digitos(valor)

    def test_rut_con_digito_verificador(self):
        self.assertEqual(digito_verificador_rut(12345678), "5")
        self.assertEqual(digito_verificador_rut(11111111), "1")
        for valor in ("12345678-5", "11111111-1", " 12345678-5 "):
            with self.subTest(valor=valor):
                validar_rut(valor)
        cuerpo_k = next(n for n in range(1000000, 1000200) if digito_verificador_rut(n) == "K")
        validar_rut(f"{cuerpo_k}-k")
        for valor in ("12345678-4", "12.345.678-5", "123456785", "12345678-", "-5", "123456789-0", "", None, "abc-d"):
            with self.subTest(valor=valor), self.assertRaises(ValidationError):
                validar_rut(valor)

    def test_entero_estricto(self):
        campo = EnteroEstricto(digitos=10, min_value=0)
        self.assertEqual(campo.clean("0000000007"), 7)
        self.assertEqual(campo.clean(" 42 "), 42)
        for valor in ("12.0", "+12", "-1", "1_000", "1e3", "12a", "1 000", "12345678901", "١٢"):
            with self.subTest(valor=valor), self.assertRaises(ValidationError):
                campo.clean(valor)


def datos_validos(**cambios):
    datos = {"modo": "MONTOS", "mercado": "ACC", "ejercicio": "2026", "instrumento": "INSTR-1",
             "fecha_pago": "2026-05-10", "valor_historico": "100", "descripcion": "Dividendo de prueba",
             "numero_dividendo": "", "factor_actualizacion": ""}
    datos.update({f"f{n}": "0" for n in range(8, 34)})
    datos["f8"] = "100"
    datos.update(cambios)
    return datos


class LargosYNumericosTests(SimpleTestCase):
    def test_formulario_valido_de_referencia(self):
        form = IngresoManualForm(datos_validos())
        self.assertTrue(form.is_valid(), form.errors)

    def test_servidor_rechaza_lo_que_el_navegador_deberia_impedir(self):
        casos = {
            "instrumento": "X" * 51, "descripcion": "D" * 201, "ejercicio": "20a6",
            "valor_historico": "12345678901", "numero_dividendo": "1.5", "f8": "1" * 17,
        }
        for campo, valor in casos.items():
            with self.subTest(campo=campo):
                form = IngresoManualForm(datos_validos(**{campo: valor}))
                self.assertFalse(form.is_valid())
                self.assertIn(campo, form.errors)

    def test_largo_maximo_exacto_se_acepta(self):
        form = IngresoManualForm(datos_validos(instrumento="X" * 50, descripcion="D" * 200,
                                               valor_historico="9999999999"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_widgets_llevan_largo_y_teclado(self):
        form = IngresoManualForm()
        esperados = {"instrumento": "50", "descripcion": "200", "valor_historico": "10",
                     "numero_dividendo": "10", "ejercicio": "4", "f8": "19", "factor_actualizacion": "19"}
        for campo, largo in esperados.items():
            with self.subTest(campo=campo):
                self.assertEqual(form.fields[campo].widget.attrs.get("maxlength"), largo)
        for campo in ("ejercicio", "valor_historico", "numero_dividendo"):
            attrs = form.fields[campo].widget.attrs
            self.assertEqual(attrs["inputmode"], "numeric")
            self.assertIn("data-solo-numeros", attrs)
            self.assertNotIn("min", attrs)
        self.assertEqual(IngresoManualForm(modo="FACTORES").fields["f8"].widget.attrs["maxlength"], "10")

    def test_filtro_de_ejercicio(self):
        attrs = FiltrosForm().fields["ejercicio"].widget.attrs
        self.assertEqual((attrs["maxlength"], attrs["pattern"]), ("4", "[0-9]{4}"))
        self.assertFalse(FiltrosForm({"ejercicio": "2O26"}).is_valid())
        self.assertTrue(FiltrosForm({"ejercicio": "2026"}).is_valid())


class FechaPagoTests(SimpleTestCase):
    """No se impone un mínimo tributario sin aprobación; sí se valida la fecha."""

    def test_formulario_manual(self):
        for valor in ("1989-12-31", "1990-01-01", timezone.localdate().isoformat()):
            with self.subTest(valor=valor):
                form = IngresoManualForm(datos_validos(fecha_pago=valor))
                self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn("min", IngresoManualForm().fields["fecha_pago"].widget.attrs)
        self.assertEqual(IngresoManualForm().fields["fecha_pago"].widget.attrs["max"], timezone.localdate().isoformat())

    def test_csv_conserva_fechas_anteriores_a_1990(self):
        from tests.test_csv_format import archivo_csv, fila_csv
        for valor in ("31-12-1989", "01-01-1990", timezone.localdate().strftime("%d-%m-%Y")):
            with self.subTest(valor=valor):
                fila = leer_csv(archivo_csv(fila_csv(fecha_pago=valor)), "FACTORES")["filas"][0]
                self.assertEqual(fila["validacion"], "VALIDA", fila["errores"])

    def test_fechas_imposibles_siguen_rechazadas_en_manual_y_csv(self):
        from tests.test_csv_format import archivo_csv, fila_csv
        form = IngresoManualForm(datos_validos(fecha_pago="1989-02-30"))
        self.assertFalse(form.is_valid())
        self.assertIn("fecha_pago", form.errors)
        fila = leer_csv(archivo_csv(fila_csv(fecha_pago="30-02-1989")), "FACTORES")["filas"][0]
        self.assertEqual(fila["validacion"], "RECHAZADA")
        self.assertEqual([error["campo"] for error in fila["errores"]], ["fecha_pago"])

    def test_ayer_y_hoy_se_aceptan_y_manana_se_rechaza(self):
        from tests.test_csv_format import archivo_csv, fila_csv
        hoy = timezone.localdate()
        for dias, valida in ((-1, True), (0, True), (1, False), (3650, False)):
            fecha = hoy + timedelta(days=dias)
            with self.subTest(dias=dias):
                form = IngresoManualForm(datos_validos(fecha_pago=fecha.isoformat()))
                self.assertEqual(form.is_valid(), valida, form.errors)
                fila = leer_csv(archivo_csv(fila_csv(fecha_pago=fecha.strftime("%d-%m-%Y"))), "FACTORES")["filas"][0]
                self.assertEqual(fila["validacion"] == "VALIDA", valida, fila["errores"])
                if not valida:
                    self.assertEqual(form.errors["fecha_pago"], [MENSAJE_FECHA_FUTURA])
                    self.assertEqual(fila["errores"], [{"campo": "fecha_pago", "motivo": MENSAJE_FECHA_FUTURA}])

    def test_el_dia_se_calcula_en_cada_validacion(self):
        datos = datos_validos(fecha_pago="2026-03-10")
        for dia, valida in ((date(2026, 3, 9), False), (date(2026, 3, 10), True), (date(2026, 3, 9), False)):
            with self.subTest(dia=dia), patch("django.utils.timezone.localdate", return_value=dia):
                form = IngresoManualForm(datos)
                self.assertEqual(form.fields["fecha_pago"].widget.attrs["max"], dia.isoformat())
                self.assertEqual(form.is_valid(), valida, form.errors)

    def test_registro_ya_guardado_con_fecha_futura_se_puede_modificar(self):
        futura = (timezone.localdate() + timedelta(days=30)).isoformat()
        form = IngresoManualForm(datos_validos(fecha_pago=futura), registro_existente=True)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn("max", form.fields["fecha_pago"].widget.attrs)


class IngresoGenericoTests(SimpleTestCase):
    def form(self, usuario, password="clave"):
        with patch("django.contrib.auth.forms.authenticate", return_value=usuario):
            form = IngresoForm(data={"username": "persona", "password": password})
            form.is_valid()
        return form

    def test_mismo_mensaje_para_inexistente_clave_mala_e_inactivo(self):
        mensajes = {
            "inexistente o clave incorrecta": self.form(None).non_field_errors(),
            "inactivo": self.form(Usuario(username="persona", is_active=False)).non_field_errors(),
        }
        for caso, errores in mensajes.items():
            with self.subTest(caso=caso):
                self.assertEqual(list(errores), [ERROR_INGRESO])
        self.assertEqual(ERROR_INGRESO, "Error de inicio de sesión.")

    def test_contrasena_con_largo_maximo(self):
        form = self.form(None, password="x" * 129)
        self.assertIn("password", form.errors)
        self.assertEqual(IngresoForm().fields["password"].widget.attrs["maxlength"], "128")

    def test_pantalla_de_ingreso_anuncia_el_error(self):
        with patch("django.contrib.auth.forms.authenticate", return_value=None):
            response = Client().post(reverse("cuentas:ingresar"), {"username": "nadie", "password": "x"})
        self.assertContains(response, ERROR_INGRESO)
        self.assertContains(response, 'role="alert"')
        self.assertNotContains(response, "incorrect")
        self.assertNotContains(response, "atajos.js")


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class AtajosTests(SimpleTestCase):
    def pagina(self, rol, corredor=True):
        local = Corredor(pk=7, nombre="Corredor Ficticio Siete") if corredor else None
        user = Usuario(pk=10, username="persona", rol=rol, corredor=local)
        parche = patch("django.contrib.auth.get_user", return_value=user)
        parche.start()
        self.addCleanup(parche.stop)
        client = Client()
        session = client.session
        session["corredor_id"] = local.pk if local else None
        ligar_cliente(client, session)
        session.save()
        client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key
        return client.get("/no-existe/").content.decode()

    def test_cada_rol_recibe_solo_sus_atajos(self):
        esperados = {"OPERADOR": {"1", "2", "3"}, "REVISION": {"1", "2"}}
        for rol, claves in esperados.items():
            with self.subTest(rol=rol):
                html = self.pagina(rol)
                for clave in "1234":
                    self.assertEqual(f'data-atajo="{clave}"' in html, clave in claves, clave)
                self.assertIn("js/atajos.js", html)
                self.assertIn('id="atajos-ayuda"', html)

    def test_admin_tiene_usuarios(self):
        html = self.pagina("ADMIN", corredor=False)
        self.assertIn(f'href="{reverse("cuentas:usuarios")}" data-atajo="4"', html)

    def test_sin_tabindex_positivo(self):
        html = self.pagina("OPERADOR")
        self.assertNotRegex(html, r'tabindex="[1-9]')
