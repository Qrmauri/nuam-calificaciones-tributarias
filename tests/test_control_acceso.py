"""Control de acceso sin base de datos: SimpleTestCase falla si una ruta llega a consultar SQL."""
import re
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.http import HttpResponse
from django.test import Client, RequestFactory, SimpleTestCase, override_settings
from django.urls import URLPattern, get_resolver, resolve, reverse
from django.urls.converters import IntConverter, StringConverter, UUIDConverter
from django.urls.resolvers import RoutePattern

from cuentas.control_acceso import (
    COOKIE_NAVEGADOR, HUELLA_AGENTE, HUELLA_SECRETO, RUTAS_PUBLICAS, ControlAccesoMiddleware, ligar,
)
from cuentas.models import Corredor, Usuario

MENSAJE = "No tienes autorización para acceder a este recurso."
METODOS = ("get", "post", "head", "put", "patch", "delete", "options")
# Copia a propósito: abrir una ruta exige cambiar también esta lista y justificarlo en la revisión.
PUBLICAS = {
    "/", "/health/live/", "/login/", "/salir/", "/cuenta/ingresar/", "/cuenta/salir/",
    "/cuenta/verificar/", "/cuenta/verificar/reenviar/", "/cuenta/autenticador/verificar/",
}
EJEMPLOS = {IntConverter: "1", StringConverter: "montos", UUIDConverter: "00000000-0000-0000-0000-000000000001"}
CHROME = "Mozilla/5.0 (X11; Linux x86_64) Chrome/143.0"
FIREFOX = "Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Firefox/146.0"


def rutas(patrones=None, prefijo="/"):
    """Todas las rutas de urls.py como direcciones concretas. Un tipo desconocido es un error, no se omite."""
    for patron in get_resolver().url_patterns if patrones is None else patrones:
        if not isinstance(patron.pattern, RoutePattern):
            raise AssertionError(f"Tipo de ruta sin cubrir: {patron!r}")
        tramo = str(patron.pattern)
        for nombre, conversor in patron.pattern.converters.items():
            tramo = re.sub(rf"<(?:\w+:)?{nombre}>", EJEMPLOS[type(conversor)], tramo)
        if isinstance(patron, URLPattern):
            yield prefijo + tramo
        else:
            yield from rutas(patron.url_patterns, prefijo + tramo)


class SinSesionTests(SimpleTestCase):
    def assertDenegado(self, response):
        self.assertEqual(response.status_code, 403)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])

    def test_toda_ruta_interna_responde_403_con_cualquier_metodo(self):
        internas = [ruta for ruta in rutas() if ruta not in PUBLICAS]
        self.assertGreater(len(internas), 35)
        for ruta in internas:
            for metodo in METODOS:
                for csrf in (False, True):
                    with self.subTest(ruta=ruta, metodo=metodo, csrf=csrf), self.assertLogs("nuam.seguridad"):
                        response = getattr(Client(enforce_csrf_checks=csrf), metodo)(ruta)
                        self.assertDenegado(response)
                        if metodo != "head":
                            self.assertContains(response, MENSAJE, status_code=403)

    def test_solo_son_publicas_las_rutas_acordadas(self):
        self.assertEqual({ruta for ruta in rutas() if resolve(ruta).view_name in RUTAS_PUBLICAS}, PUBLICAS)
        self.assertEqual({resolve(ruta).view_name for ruta in PUBLICAS}, RUTAS_PUBLICAS)

    def test_las_rutas_publicas_no_responden_403(self):
        for ruta in PUBLICAS:
            with self.subTest(ruta=ruta):
                self.assertIn(self.client.get(ruta).status_code, (200, 302, 405))

    @override_settings(ROOT_URLCONF="tests.rutas_nuevas")
    def test_una_ruta_nueva_nace_protegida(self):
        for ruta in ("/nueva/", "/nueva-sin-nombre/"):
            with self.assertLogs("nuam.seguridad"):
                response = self.client.get(ruta)
            self.assertDenegado(response)
            self.assertNotContains(response, "contenido interno", status_code=403)

    def test_direccion_inexistente_sigue_en_404(self):
        for ruta in ("/no-existe/", "/calificaciones/abc/", "/static/no-existe.css"):
            self.assertEqual(self.client.get(ruta).status_code, 404)

    def test_portada_termina_en_el_ingreso(self):
        response = self.client.get("/", follow=True)
        self.assertEqual(response.redirect_chain, [(reverse("cuentas:ingresar"), 302)])
        self.assertContains(response, "<h1>Iniciar sesión</h1>", html=True)

    def test_403_es_generico_y_ofrece_ingresar(self):
        with self.assertLogs("nuam.seguridad"):
            response = self.client.get(reverse("calificaciones:detalle", args=[1]))
        self.assertContains(response, "<h1>Acceso denegado</h1>", html=True, status_code=403)
        self.assertContains(response, f'href="{reverse("cuentas:ingresar")}"', status_code=403)
        self.assertNotContains(response, "sin_sesion", status_code=403)
        self.assertNotContains(response, 'aria-label="Principal"', status_code=403)

    def test_cookie_de_sesion_vacia_no_cuenta_como_sesion(self):
        self.client.cookies[settings.SESSION_COOKIE_NAME] = ""
        with self.assertLogs("nuam.seguridad"):
            self.assertDenegado(self.client.get(reverse("cuentas:cuenta")))


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class CookieDesconocidaTests(SimpleTestCase):
    def test_va_al_ingreso_con_next_y_sin_bucle(self):
        for metodo in ("get", "post"):
            client = Client()
            client.cookies[settings.SESSION_COOKIE_NAME] = "vencida"
            client.cookies[COOKIE_NAVEGADOR] = "anterior"
            destino = reverse("calificaciones:listado") + "?page=2"
            response = getattr(client, metodo)(destino)
            self.assertRedirects(response, "/cuenta/ingresar/?next=/calificaciones/%3Fpage%3D2",
                                 fetch_redirect_response=False)
            self.assertEqual(response.cookies[COOKIE_NAVEGADOR]["max-age"], 0)
            self.assertEqual(client.get(response.url).status_code, 200)


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class NavegadorTests(SimpleTestCase):
    def setUp(self):
        self.user = Usuario(pk=10, username="persona", rol="OPERADOR",
                            corredor=Corredor(pk=7, nombre="Corredor Ficticio Siete"))
        parche = patch("django.contrib.auth.get_user", return_value=self.user)
        parche.start()
        self.addCleanup(parche.stop)

    def cliente(self, agente=CHROME, agente_ingreso=CHROME, secreto=None, ligada=True):
        client = Client(HTTP_USER_AGENT=agente)
        session = SessionStore()
        session["corredor_id"] = 7
        if ligada:
            propio = ligar(session, agente_ingreso)
            client.cookies[COOKIE_NAVEGADOR] = propio if secreto is None else secreto
        session.save()
        client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key
        return client

    def assertCerrada(self, client, ruta="/cuenta/"):
        with self.assertLogs("nuam.seguridad") as registro:
            response = client.get(ruta)
        self.assertContains(response, MENSAJE, status_code=403)
        self.assertNotContains(response, "persona", status_code=403)
        self.assertNotContains(response, "navegador", status_code=403)
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 0)
        self.assertIn("usuario=persona", registro.output[0])
        self.assertIn("motivo=otro_navegador", registro.output[0])

    def test_mismo_navegador_entra(self):
        response = self.cliente().get(reverse("cuentas:administracion"))
        self.assertContains(response, "persona", status_code=403)  # 403 por rol: la sesión sigue abierta

    def test_otro_secreto_o_ninguno_cierra_la_sesion(self):
        for secreto in ("otro-secreto", "", "ñ", "x" * 5000):
            with self.subTest(secreto=secreto[:5]):
                self.assertCerrada(self.cliente(secreto=secreto))

    def test_otro_tipo_de_navegador_cierra_la_sesion(self):
        self.assertCerrada(self.cliente(agente=FIREFOX))

    def test_tampoco_revela_la_cuenta_en_rutas_publicas_o_inexistentes(self):
        for ruta in ("/no-existe/", "/cuenta/ingresar/", "/"):
            with self.subTest(ruta=ruta):
                self.assertCerrada(self.cliente(agente=FIREFOX), ruta)

    def test_sesion_anterior_a_la_actualizacion_vuelve_a_ingresar(self):
        client = self.cliente(ligada=False)
        response = client.get(reverse("calificaciones:listado"))
        self.assertRedirects(response, "/cuenta/ingresar/?next=/calificaciones/", fetch_redirect_response=False)
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 0)

    def test_la_sesion_guarda_huellas_y_no_los_valores(self):
        session = {}
        secreto = ligar(session, CHROME)
        self.assertGreaterEqual(len(secreto), 43)
        self.assertEqual(set(session), {HUELLA_SECRETO, HUELLA_AGENTE})
        self.assertNotIn(secreto, str(session))
        self.assertNotIn(CHROME, str(session))
        self.assertNotEqual(secreto, ligar({}, CHROME))


class CookieNavegadorTests(SimpleTestCase):
    def respuesta(self, **cookies):
        request = RequestFactory().get("/cuenta/ingresar/")
        request.session, request.user = {}, AnonymousUser()
        request.COOKIES.update(cookies)

        def vista(request):
            request.user = Usuario(pk=1, username="a")
            request.secreto_navegador = "secreto-ficticio"
            return HttpResponse()
        return ControlAccesoMiddleware(vista)(request)

    def test_atributos_iguales_a_los_de_la_sesion(self):
        for segura in (False, True):
            with self.settings(SESSION_COOKIE_SECURE=segura):
                cookie = self.respuesta().cookies[COOKIE_NAVEGADOR]
            self.assertTrue(cookie["httponly"])
            self.assertEqual(cookie["samesite"], "Lax")
            self.assertEqual(bool(cookie["secure"]), segura)
            self.assertEqual(cookie["max-age"], "")  # termina al cerrar el navegador, como la sesión

    def test_un_ingreso_nuevo_reemplaza_la_cookie_anterior(self):
        self.assertEqual(self.respuesta(nuam_navegador="viejo").cookies[COOKIE_NAVEGADOR].value, "secreto-ficticio")


class RegistroTests(SimpleTestCase):
    FORMATO = (r"^WARNING:nuam\.seguridad:acceso_denegado ref=[0-9A-F]{8} usuario=\S+ metodo=\S+ "
               r"ruta=/\S* motivo=(sin_sesion|otro_navegador|sin_permiso|sesion_invalidada)$")

    def test_una_linea_con_la_misma_referencia_y_sin_datos_enviados(self):
        self.client.cookies["otra"] = "valor-de-cookie"
        with self.assertLogs("nuam.seguridad") as registro:
            response = self.client.post("/calificaciones/confirmar/?token=parametro-privado",
                                        {"password": "clave-privada", "codigo": "123456"},
                                        HTTP_USER_AGENT="agente-privado")
        self.assertEqual(len(registro.output), 1)
        linea = registro.output[0]
        self.assertRegex(linea, self.FORMATO)
        self.assertIn("ruta=/calificaciones/confirmar/ ", linea)
        self.assertContains(response, re.search(r"ref=(\w+)", linea).group(1), status_code=403)
        for privado in ("parametro-privado", "clave-privada", "123456", "valor-de-cookie", "agente-privado"):
            self.assertNotIn(privado, linea)

    def test_la_referencia_cambia_en_cada_rechazo(self):
        with self.assertLogs("nuam.seguridad") as registro:
            for _ in range(20):
                self.client.get("/cuenta/")
        self.assertEqual(len({re.search(r"ref=(\w+)", linea).group(1) for linea in registro.output}), 20)

    def test_la_ruta_no_puede_inventar_registros(self):
        for sucio in ("%0a", "%0d%0a", "%0D", "%E2%80%A8", "%C2%85", "%1b[2K", "%20"):
            with self.subTest(sucio=sucio), self.assertLogs("nuam.seguridad") as registro:
                self.assertEqual(self.client.get(f"/cargas/plantilla/x{sucio}motivo=falso/").status_code, 403)
            self.assertEqual(len(registro.output), 1)
            self.assertEqual(len(registro.output[0].splitlines()), 1)
            self.assertRegex(registro.output[0], self.FORMATO)
            self.assertNotIn("\x1b", registro.output[0])

    def test_la_hora_la_agrega_el_formato_del_log(self):
        self.assertIn("%(asctime)s", settings.LOGGING["formatters"]["simple"]["format"])
        self.assertEqual(settings.LOGGING["loggers"]["nuam.seguridad"]["handlers"], ["console"])
