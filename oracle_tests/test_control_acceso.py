"""Control de acceso de extremo a extremo: sesiones reales en Oracle e ingresos por formulario."""
import re
import secrets
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pyotp
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from auditoria.models import LogOperacion
from calificaciones.forms import IngresoManualForm
from calificaciones.services import confirmar_ingreso, preparar_ingreso
from cargas.models import Carga
from cuentas import otp, totp
from cuentas.control_acceso import COOKIE_NAVEGADOR, HUELLA_AGENTE, HUELLA_SECRETO
from cuentas.models import AutenticadorTOTP, Corredor, Usuario
from tests.test_control_acceso import completa
from tests.test_ingreso_manual import datos_ingreso

MENSAJE = "No encontramos lo que buscas"
CHROME = "Mozilla/5.0 (X11; Linux x86_64) Chrome/143.0"
FIREFOX = "Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Firefox/146.0"


class ControlAccesoOracleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = secrets.token_urlsafe(24)
        cls.a = Corredor.objects.create(nombre="A ficticio acceso")
        cls.b = Corredor.objects.create(nombre="B ficticio acceso")
        for nombre, rol, corredor, extra in (
                ("op_a", "OPERADOR", cls.a, {}), ("op_b", "OPERADOR", cls.b, {}), ("rev_a", "REVISION", cls.a, {}),
                ("op_otp", "OPERADOR", cls.a, {"otp_habilitado": True, "email": "op@example.invalid"}),
                ("admin", "ADMIN", None, {"email": "admin@example.invalid"})):
            setattr(cls, nombre, Usuario.objects.create_user(
                username=f"acceso_{nombre}", password=cls.password, rol=rol, corredor=corredor, **extra))

    def ingresar(self, user, client=None, agente=CHROME, destino=""):
        """Ingreso real por formulario, con código si la cuenta lo pide."""
        client = client or Client(HTTP_USER_AGENT=agente)
        response = client.post(reverse("cuentas:ingresar"),
                               {"username": user.username, "password": self.password, "next": destino})
        if user.requiere_otp:
            self.assertRedirects(response, reverse("cuentas:verificar-otp"), fetch_redirect_response=False)
            self.assertNotIn(COOKIE_NAVEGADOR, client.cookies)
            codigo = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()
            response = client.post(reverse("cuentas:verificar-otp"), {"codigo": codigo})
        self.assertEqual(response.status_code, 302)
        return client, response

    def copiar(self, origen, agente=CHROME, cookies=(settings.SESSION_COOKIE_NAME,)):
        otro = Client(HTTP_USER_AGENT=agente)
        for nombre in cookies:
            otro.cookies[nombre] = origen.cookies[nombre].value
        return otro

    def assertLigada(self, client):
        cookie = client.cookies[COOKIE_NAVEGADOR]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        guardado = client.session.items()
        self.assertIn(HUELLA_SECRETO, dict(guardado))
        self.assertIn(HUELLA_AGENTE, dict(guardado))
        self.assertNotIn(cookie.value, str(guardado))
        self.assertNotIn(CHROME, str(guardado))
        self.assertEqual(client.get(reverse("cuentas:cuenta")).status_code, 200)

    def assertRechazoYCierre(self, intruso, original, user):
        clave = original.cookies[settings.SESSION_COOKIE_NAME].value
        with self.assertLogs("nuam.seguridad") as registro:
            response = intruso.get(reverse("cuentas:cuenta"))
        self.assertEqual(completa(response)[:3], completa(Client().get("/no-existe/"))[:3])
        self.assertNotContains(response, user.username, status_code=404)
        self.assertIn(f"usuario={user.username} ", registro.output[0])
        self.assertIn("motivo=otro_navegador", registro.output[0])
        self.assertFalse(Session.objects.filter(session_key=clave).exists())
        # La sesión copiada también termina para su dueño, que vuelve al ingreso.
        response = original.get(reverse("cuentas:cuenta"))
        self.assertRedirects(response, "/cuenta/ingresar/?next=/cuenta/")

    def test_ingreso_con_contrasena_queda_ligado(self):
        for user in (self.op_a, self.rev_a):
            client, _ = self.ingresar(user)
            self.assertLigada(client)

    def test_ingreso_con_codigo_por_correo_queda_ligado_solo_al_final(self):
        for user in (self.op_otp, self.admin):
            client, _ = self.ingresar(user)
            self.assertLigada(client)

    def test_ingreso_con_autenticador_queda_ligado_solo_al_final(self):
        ahora = timezone.now().replace(microsecond=0)
        self.assertTrue(totp.preparar(self.admin, self.password))
        cifrado = AutenticadorTOTP.objects.get(usuario=self.admin).pendiente_cifrado
        generador = pyotp.TOTP(totp.cifrador().decrypt(cifrado.encode()).decode())
        with patch("cuentas.totp.timezone.now", return_value=ahora):
            self.assertIsNotNone(totp.activar(self.admin, generador.at(ahora)))
        client = Client(HTTP_USER_AGENT=CHROME)
        response = client.post(reverse("cuentas:ingresar"), {"username": self.admin.username, "password": self.password})
        self.assertRedirects(response, reverse("cuentas:verificar-autenticador"), fetch_redirect_response=False)
        self.assertNotIn(COOKIE_NAVEGADOR, client.cookies)
        self.assertEqual(client.get(reverse("cuentas:cuenta")).status_code, 302)
        despues = ahora + timedelta(seconds=30)
        with patch("cuentas.totp.timezone.now", return_value=despues):
            client.post(reverse("cuentas:verificar-autenticador"), {"codigo": generador.at(despues)})
        self.assertLigada(client)
        self.assertRechazoYCierre(self.copiar(client), client, self.admin)

    def test_etapa_pendiente_no_es_una_sesion_autenticada(self):
        client = Client(HTTP_USER_AGENT=CHROME)
        client.post(reverse("cuentas:ingresar"), {"username": self.op_otp.username, "password": self.password})
        self.assertIn(otp.PENDIENTE, client.session)
        self.assertNotIn("_auth_user_id", client.session)
        self.assertNotIn(HUELLA_SECRETO, client.session)
        for ruta in ("calificaciones:listado", "cuentas:cuenta", "cargas:nueva"):
            self.assertRedirects(client.get(reverse(ruta)), "/cuenta/ingresar/?next=" + reverse(ruta))

    def test_cookie_copiada_a_otro_navegador_se_rechaza_y_cierra(self):
        for user in (self.op_a, self.rev_a, self.admin):
            with self.subTest(rol=user.rol):
                client, _ = self.ingresar(user)
                self.assertRechazoYCierre(self.copiar(client, FIREFOX), client, user)

    def test_cookie_copiada_a_otro_perfil_del_mismo_navegador(self):
        client, _ = self.ingresar(self.op_a)
        self.assertRechazoYCierre(self.copiar(client), client, self.op_a)

    def test_misma_cookie_con_el_secreto_de_otra_sesion(self):
        client, _ = self.ingresar(self.op_a)
        ajeno, _ = self.ingresar(self.op_b)
        intruso = self.copiar(client)
        intruso.cookies[COOKIE_NAVEGADOR] = ajeno.cookies[COOKIE_NAVEGADOR].value
        self.assertRechazoYCierre(intruso, client, self.op_a)
        self.assertEqual(ajeno.get(reverse("cuentas:cuenta")).status_code, 200)

    def test_ambas_cookies_con_otro_tipo_de_navegador(self):
        client, _ = self.ingresar(self.op_a)
        clave = client.cookies[settings.SESSION_COOKIE_NAME].value
        copia = self.copiar(client, FIREFOX, (settings.SESSION_COOKIE_NAME, COOKIE_NAVEGADOR))
        with self.assertLogs("nuam.seguridad") as registro:
            response = copia.get(reverse("cuentas:cuenta"))
        self.assertRedirects(response, "/cuenta/ingresar/?next=/cuenta/")
        self.assertRegex(registro.output[0], f"usuario={self.op_a.username} .*motivo=cambio_agente$")
        self.assertFalse(Session.objects.filter(session_key=clave).exists())

    def test_cambiar_el_agente_despues_de_ingresar_permite_volver_a_entrar(self):
        client, _ = self.ingresar(self.op_a)
        clave = client.cookies[settings.SESSION_COOKIE_NAME].value
        client.defaults["HTTP_USER_AGENT"] = FIREFOX
        destino = reverse("calificaciones:listado")
        with self.assertLogs("nuam.seguridad") as registro:
            response = client.get(destino)
        self.assertRedirects(response, f"/cuenta/ingresar/?next={destino}")
        self.assertIn("motivo=cambio_agente", registro.output[0])
        self.assertFalse(Session.objects.filter(session_key=clave).exists())
        response = client.post(response.url, {"username": self.op_a.username, "password": self.password})
        self.assertRedirects(response, destino)

    def test_limite_declarado_copiar_todo_en_el_mismo_tipo_de_navegador(self):
        client, _ = self.ingresar(self.op_a)
        copia = self.copiar(client, CHROME, (settings.SESSION_COOKIE_NAME, COOKIE_NAVEGADOR))
        self.assertEqual(copia.get(reverse("cuentas:cuenta")).status_code, 200)

    def test_un_envio_con_cookie_copiada_no_cambia_nada(self):
        client, _ = self.ingresar(self.op_a)
        pagina = client.post(reverse("calificaciones:nuevo"), datos_ingreso())
        intruso = self.copiar(client, FIREFOX)
        response = intruso.post(reverse("calificaciones:confirmar"), {"token": pagina.context["token"]})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(LogOperacion.objects.count(), 0)

    def test_sin_sesion_propio_ajeno_inexistente_y_direccion_falsa_son_identicos(self):
        uno, otro = self.alta(self.op_a), self.alta(self.op_b)
        rutas = [reverse(f"calificaciones:{nombre}", args=[pk]) for pk in (uno.pk, otro.pk, otro.pk + 9999)
                 for nombre in ("detalle", "historial", "modificar", "anular", "reactivar")]
        for metodo in ("get", "post"):
            respuestas = {completa(getattr(Client(HTTP_USER_AGENT=CHROME), metodo)(ruta))
                          for ruta in (*rutas, "/no-existe/", "/calificaciones/abc/")}
            self.assertEqual(len(respuestas), 1)
            self.assertEqual(respuestas.pop()[0], 404)

    def test_cookie_copiada_propio_ajeno_inexistente_y_direccion_falsa_son_identicos(self):
        uno, otro = self.alta(self.op_a), self.alta(self.op_b)
        respuestas = set()
        for ruta in (*(reverse("calificaciones:detalle", args=[pk]) for pk in (uno.pk, otro.pk, otro.pk + 9999)),
                     "/no-existe/"):
            client, _ = self.ingresar(self.op_a)
            respuestas.add(completa(self.copiar(client, FIREFOX).get(ruta)))
            self.assertNotIn("_auth_user_id", client.session)
        self.assertEqual(len(respuestas), 1)
        self.assertEqual(respuestas.pop()[0], 404)

    def test_rol_sin_permiso_recibe_el_mismo_403_exista_o_no_el_registro(self):
        propia, ajena = self.alta(self.op_a), self.alta(self.op_b)
        logs = [LogOperacion.objects.get(corredor=c).pk for c in (self.a, self.b)]
        cargas = [self.carga(self.op_a), self.carga(self.op_b)]
        calificaciones, falso = [propia.pk, ajena.pk, ajena.pk + 9999], 10 ** 9
        usuarios, corredores = [self.op_a.pk, self.op_b.pk, falso], [self.a.pk, self.b.pk, falso]
        casos = {
            self.op_a: [("calificaciones:" + nombre, calificaciones) for nombre in
                        ("modificar", "ajustar-modificacion", "confirmar-modificacion", "anular", "reactivar")]
                       + [("auditoria:detalle", [*logs, falso])],
            self.rev_a: [("cargas:confirmar", [*cargas, uuid4()]), ("cargas:cancelar", [*cargas, uuid4()])],
        }
        comunes = [("cuentas:usuario-editar", usuarios), ("cuentas:usuario-clave", usuarios),
                   ("cuentas:corredor-editar", corredores), ("catalogo:editar", [8, 20, falso])]
        solo_post = {"calificaciones:ajustar-modificacion", "calificaciones:confirmar-modificacion",
                     "cargas:confirmar", "cargas:cancelar"}
        for user, rutas in casos.items():
            client, _ = self.ingresar(user)
            for nombre, objetivos in rutas + comunes:
                metodos = {"auditoria:detalle": ("get",)}.get(nombre, ("post",) if nombre in solo_post else ("get", "post"))
                for metodo in metodos:
                    with self.subTest(rol=user.rol, ruta=nombre, metodo=metodo):
                        respuestas = {self.sin_azar(getattr(client, metodo)(reverse(nombre, args=[pk])))
                                      for pk in objetivos}
                        self.assertEqual(len(respuestas), 1)
                        respuesta = respuestas.pop()
                        self.assertEqual(respuesta[0], 403)
                        self.assertIn("No tienes acceso a esta página", respuesta[2])

    def test_sesion_vencida_vuelve_al_ingreso_y_despues_al_destino(self):
        client, _ = self.ingresar(self.op_a)
        clave = client.cookies[settings.SESSION_COOKIE_NAME].value
        Session.objects.filter(session_key=clave).update(expire_date=timezone.now() - timedelta(seconds=1))
        response = client.get(reverse("calificaciones:listado") + "?mercado=ACC")
        self.assertRedirects(response, "/cuenta/ingresar/?next=/calificaciones/%3Fmercado%3DACC")
        _, response = self.ingresar(self.op_a, client, destino="/calificaciones/?mercado=ACC")
        self.assertRedirects(response, "/calificaciones/?mercado=ACC")

    def test_sesion_anterior_a_la_actualizacion_vuelve_a_ingresar(self):
        client, _ = self.ingresar(self.op_a)
        session = client.session
        del session[HUELLA_SECRETO], session[HUELLA_AGENTE]
        session.save()
        self.assertRedirects(client.get(reverse("cuentas:cuenta")), "/cuenta/ingresar/?next=/cuenta/")
        self.assertFalse(Session.objects.filter(session_key=session.session_key).exists())

    def test_cada_ingreso_rota_el_secreto_y_salir_lo_borra(self):
        client, _ = self.ingresar(self.op_a)
        primero = client.cookies[COOKIE_NAVEGADOR].value
        clave = client.cookies[settings.SESSION_COOKIE_NAME].value
        response = client.post(reverse("cuentas:salir"))
        self.assertRedirects(response, reverse("cuentas:ingresar"))
        self.assertEqual(response.cookies[COOKIE_NAVEGADOR]["max-age"], 0)
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 0)
        self.assertFalse(Session.objects.filter(session_key=clave).exists())
        client = Client(HTTP_USER_AGENT=CHROME)  # el navegador ya descartó ambas cookies
        self.assertEqual(client.get(reverse("cuentas:cuenta")).status_code, 404)
        self.ingresar(self.op_a, client)
        self.assertNotEqual(client.cookies[COOKIE_NAVEGADOR].value, primero)
        self.assertLigada(client)

    def test_portada_con_sesion_lleva_a_mi_cuenta(self):
        client, _ = self.ingresar(self.op_a)
        response = client.get("/", follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("cuentas:cuenta"))
        self.assertEqual(response.status_code, 200)

    def test_uso_normal_y_limites_de_los_tres_roles(self):
        casos = {self.op_a: ({"calificaciones:listado", "calificaciones:nuevo", "cargas:listado", "cargas:nueva"},
                             {"auditoria:listado", "cuentas:usuarios", "catalogo:listado"}),
                 self.rev_a: ({"calificaciones:listado", "cargas:listado", "auditoria:listado"},
                              {"calificaciones:nuevo", "cargas:nueva", "cuentas:usuarios"}),
                 self.admin: ({"cuentas:administracion", "cuentas:usuarios", "cuentas:corredores",
                               "auditoria:listado", "catalogo:listado"}, {"cuentas:mi-corredor"})}
        for user, (permitidas, negadas) in casos.items():
            client, _ = self.ingresar(user)
            for ruta in permitidas:
                with self.subTest(rol=user.rol, ruta=ruta):
                    self.assertEqual(client.get(reverse(ruta)).status_code, 200)
            for ruta in negadas:
                with self.subTest(rol=user.rol, ruta=ruta), self.assertLogs("nuam.seguridad") as registro:
                    response = client.get(reverse(ruta))
                    self.assertContains(response, "No tienes acceso a esta página", status_code=403)
                    self.assertIn(f"usuario={user.username} ", registro.output[0])
                    self.assertIn("motivo=sin_permiso", registro.output[0])
            self.assertEqual(client.get(reverse("cuentas:cuenta")).status_code, 200)

    def alta(self, user):
        request = Client().get(reverse("cuentas:ingresar")).wsgi_request
        request.user, request.session = user, {"corredor_id": user.corredor_id}
        form = IngresoManualForm(datos_ingreso())
        self.assertTrue(form.is_valid(), form.errors)
        return confirmar_ingreso(request, preparar_ingreso(request, form))[0]

    def carga(self, user):
        return Carga.objects.create(corredor=user.corredor, usuario=user, tipo="MONTOS", nombre_archivo="ficticio.csv",
                                    hash_archivo="0" * 64, hash_informe="0" * 64, version_csv="1", version_reglas="1",
                                    estado="LISTA", total_leidas=1, total_validas=1, rechazadas_validacion=0).pk

    def sin_azar(self, response):
        """Respuesta completa, sin el token CSRF ni la referencia: cambian en cada solicitud."""
        cuerpo = re.sub(r'name="csrfmiddlewaretoken" value="\w+"|Referencia: \w+', "", response.content.decode())
        return response.status_code, response.reason_phrase, cuerpo, tuple(sorted(response.items())), \
            tuple(sorted(response.cookies))

    def assertMismo404(self, client, metodo, ajena, inexistente):
        respuestas = {self.sin_azar(getattr(client, metodo)(ruta)) for ruta in (ajena, inexistente)}
        self.assertEqual(len(respuestas), 1)
        self.assertEqual(respuestas.pop()[0], 404)

    def test_registro_ajeno_e_inexistente_son_el_mismo_404(self):
        ajena = self.alta(self.op_b)
        log_ajeno = LogOperacion.objects.get(corredor=self.b)
        for user, rutas in ((self.op_a, ("detalle", "historial")),
                            (self.rev_a, ("detalle", "historial", "modificar", "anular", "reactivar"))):
            client, _ = self.ingresar(user)
            for ruta in rutas:
                with self.subTest(rol=user.rol, ruta=ruta):
                    nombre = f"calificaciones:{ruta}"
                    self.assertMismo404(client, "get", reverse(nombre, args=[ajena.pk]),
                                        reverse(nombre, args=[ajena.pk + 9999]))
        self.assertMismo404(client, "get", reverse("auditoria:detalle", args=[log_ajeno.pk]),
                            reverse("auditoria:detalle", args=[log_ajeno.pk + 9999]))

    def test_carga_ajena_e_inexistente_son_el_mismo_404(self):
        ajena = self.carga(self.op_b)
        client, _ = self.ingresar(self.op_a)
        for metodo, ruta in (("get", "detalle"), ("post", "confirmar"), ("post", "cancelar"), ("get", "rechazos")):
            with self.subTest(ruta=ruta):
                self.assertMismo404(client, metodo, reverse(f"cargas:{ruta}", args=[ajena]),
                                    reverse(f"cargas:{ruta}", args=[uuid4()]))

    def test_registro_de_rechazos_sin_secretos(self):
        client, _ = self.ingresar(self.op_otp)
        codigo = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()
        privados = [client.cookies[settings.SESSION_COOKIE_NAME].value, client.cookies[COOKIE_NAVEGADOR].value,
                    client.session[HUELLA_SECRETO], client.session[HUELLA_AGENTE], self.password, codigo,
                    "parametro-privado", "Firefox"]
        intruso = self.copiar(client, FIREFOX)
        with self.assertLogs("nuam.seguridad", level="DEBUG") as registro:
            client.get(reverse("auditoria:listado") + "?q=parametro-privado")
            intruso.get(reverse("cuentas:cuenta") + "?q=parametro-privado")
            Client().get(reverse("cuentas:cuenta") + "?q=parametro-privado")
        lineas = [linea for linea in registro.output if "acceso_denegado" in linea]
        self.assertEqual([re.search(r"motivo=(\w+)", linea).group(1) for linea in lineas],
                         ["sin_permiso", "otro_navegador", "sin_sesion"])
        for privado in privados:
            self.assertNotIn(privado, "\n".join(lineas))
