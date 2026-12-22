"""Control de acceso sin base de datos: SimpleTestCase falla si una ruta llega a consultar SQL."""
import re
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.http import HttpResponse
from django.test import Client, RequestFactory, SimpleTestCase, override_settings
from django.urls import Resolver404, URLPattern, get_resolver, resolve, reverse
from django.urls.converters import IntConverter, StringConverter, UUIDConverter
from django.urls.resolvers import RoutePattern

from cuentas.control_acceso import (
    COOKIE_NAVEGADOR, HUELLA_AGENTE, HUELLA_SECRETO, RUTA_INEXISTENTE, RUTAS_PUBLICAS,
    ControlAccesoMiddleware, ligar,
)
from cuentas.models import Corredor, Usuario

MENSAJE = "No encontramos lo que buscas"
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


def completa(response):
    """Todo lo que recibe el navegador: estado, cuerpo, cabeceras y cookies."""
    return (response.status_code, response.reason_phrase, response.content,
            tuple(sorted(response.items())), response.cookies.output())


class SinSesionTests(SimpleTestCase):
    def test_toda_ruta_interna_responde_igual_que_una_inexistente(self):
        internas = [ruta for ruta in rutas() if ruta not in PUBLICAS]
        self.assertGreater(len(internas), 35)
        for metodo in METODOS:
            for csrf in (False, True):
                inexistente = completa(getattr(Client(enforce_csrf_checks=csrf), metodo)("/no-existe/"))
                self.assertEqual(inexistente[0], 404)
                for ruta in internas:
                    for direccion in (ruta, ruta.rstrip("/"), ruta + "?a=1"):
                        with self.subTest(ruta=direccion, metodo=metodo, csrf=csrf), self.assertLogs("nuam.seguridad"):
                            response = getattr(Client(enforce_csrf_checks=csrf), metodo)(direccion)
                            self.assertEqual(completa(response), inexistente)

    def test_solo_son_publicas_las_rutas_acordadas(self):
        self.assertEqual({ruta for ruta in rutas() if resolve(ruta).view_name in RUTAS_PUBLICAS}, PUBLICAS)
        self.assertEqual({resolve(ruta).view_name for ruta in PUBLICAS}, RUTAS_PUBLICAS)

    def test_las_rutas_publicas_funcionan_y_completan_la_barra_final(self):
        for ruta in PUBLICAS:
            with self.subTest(ruta=ruta):
                self.assertIn(self.client.get(ruta).status_code, (200, 302, 405))
                if ruta != "/":
                    self.assertRedirects(self.client.get(ruta.rstrip("/")), ruta, 301, fetch_redirect_response=False)

    def test_la_ruta_usada_para_ocultar_no_existe(self):
        with self.assertRaises(Resolver404):
            resolve(RUTA_INEXISTENTE)

    @override_settings(ROOT_URLCONF="tests.rutas_nuevas")
    def test_una_ruta_nueva_nace_protegida(self):
        for ruta in ("/nueva/", "/nueva-sin-nombre/"):
            with self.assertLogs("nuam.seguridad"):
                response = self.client.get(ruta)
            self.assertEqual(completa(response), completa(self.client.get("/no-existe/")))

    def test_404_generico_ofrece_ingresar_y_no_lleva_referencia(self):
        with self.assertLogs("nuam.seguridad"):
            response = self.client.get(reverse("calificaciones:detalle", args=[1]))
        self.assertContains(response, f"<h1>{MENSAJE}</h1>", html=True, status_code=404)
        self.assertContains(response, f'href="{reverse("cuentas:ingresar")}"', status_code=404)
        for texto in ("Referencia", "denegado", "autorización", "no existe", 'aria-label="Principal"'):
            self.assertNotContains(response, texto, status_code=404)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])

    def test_una_direccion_inexistente_no_se_registra_como_rechazo(self):
        with self.assertNoLogs("nuam.seguridad"):
            self.assertEqual(self.client.get("/no-existe/").status_code, 404)

    def test_portada_termina_en_el_ingreso(self):
        response = self.client.get("/", follow=True)
        self.assertEqual(response.redirect_chain, [(reverse("cuentas:ingresar"), 302)])
        self.assertContains(response, "<h1>Iniciar sesión</h1>", html=True)

    def test_cookie_de_sesion_vacia_no_cuenta_como_sesion(self):
        self.client.cookies[settings.SESSION_COOKIE_NAME] = ""
        with self.assertLogs("nuam.seguridad"):
            self.assertEqual(self.client.get(reverse("cuentas:cuenta")).status_code, 404)


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class CookieDesconocidaTests(SimpleTestCase):
    def cliente(self):
        client = Client()
        client.cookies[settings.SESSION_COOKIE_NAME] = "vencida"
        client.cookies[COOKIE_NAVEGADOR] = "anterior"
        return client

    def test_va_al_ingreso_con_next_y_sin_bucle(self):
        for metodo in ("get", "post"):
            client = self.cliente()
            response = getattr(client, metodo)(reverse("calificaciones:listado") + "?page=2")
            self.assertRedirects(response, "/cuenta/ingresar/?next=/calificaciones/%3Fpage%3D2",
                                 fetch_redirect_response=False)
            self.assertEqual(response.cookies[COOKIE_NAVEGADOR]["max-age"], 0)
            self.assertEqual(client.get(response.url).status_code, 200)

    def test_una_cookie_inventada_no_distingue_lo_que_existe(self):
        for ruta in ("/calificaciones/1/", "/calificaciones/1", "/no-existe/", "/no-existe", "/calificaciones/abc/"):
            for metodo in METODOS:
                with self.subTest(ruta=ruta, metodo=metodo):
                    response = getattr(self.cliente(), metodo)(ruta)
                    self.assertEqual(response.status_code, 302)
                    self.assertEqual(response.url, f"/cuenta/ingresar/?next={ruta}")
                    self.assertEqual(response.content, b"")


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

    def assertCerrada(self, client, ruta="/cuenta/", motivo="otro_navegador", metodo="get"):
        with self.assertLogs("nuam.seguridad") as registro:
            response = getattr(client, metodo)(ruta)
        self.assertNotIn(b"persona", response.content)
        self.assertEqual(len(registro.output), 1)
        self.assertEqual(response.cookies[settings.SESSION_COOKIE_NAME]["max-age"], 0)
        self.assertIn("usuario=persona", registro.output[0])
        self.assertRegex(registro.output[0], f"motivo={motivo}$")
        return response

    def test_mismo_navegador_entra(self):
        response = self.cliente().get(reverse("cuentas:administracion"))
        self.assertContains(response, "persona", status_code=403)  # 403 por rol: la sesión sigue abierta

    def test_otro_secreto_o_ninguno_cierra_la_sesion(self):
        for secreto in ("otro-secreto", "", "ñ", "x" * 5000):
            with self.subTest(secreto=secreto[:5]):
                self.assertCerrada(self.cliente(secreto=secreto))

    def test_solo_cambia_el_agente_vuelve_al_ingreso_como_una_sesion_vencida(self):
        for ruta, destino in (("/calificaciones/?page=2", "/calificaciones/%3Fpage%3D2"), ("/cuenta", "/cuenta"),
                              ("/no-existe/", "/no-existe/")):
            for metodo in ("get", "post"):
                with self.subTest(ruta=ruta, metodo=metodo):
                    client = self.cliente(agente=FIREFOX)
                    response = self.assertCerrada(client, ruta, "cambio_agente", metodo)
                    self.assertRedirects(response, f"/cuenta/ingresar/?next={destino}", fetch_redirect_response=False)
                    self.assertEqual(response.cookies[COOKIE_NAVEGADOR]["max-age"], 0)
                    with self.assertNoLogs("nuam.seguridad"):  # sin bucle: el ingreso ya no ve la sesión
                        self.assertEqual(client.get(response.url).status_code, 200)

    def test_al_cambiar_el_agente_next_no_sale_del_sitio(self):
        client = self.cliente(agente=FIREFOX)
        with self.assertLogs("nuam.seguridad"):
            response = client.get("/x/", PATH_INFO="//otro.example/x/")
        self.assertTrue(response.url.startswith("/cuenta/ingresar/?next="))
        self.assertNotContains(client.get(response.url), "otro.example")  # el ingreso descarta un destino externo

    def test_agente_distinto_sin_el_secreto_no_llega_al_ingreso(self):
        for secreto in ("otro", ""):
            self.assertEqual(self.assertCerrada(self.cliente(agente=FIREFOX, secreto=secreto)).status_code, 404)

    def test_cookie_copiada_responde_igual_que_una_direccion_inexistente(self):
        for agente, secreto in ((FIREFOX, "otro"), (FIREFOX, ""), (CHROME, "otro"), (CHROME, "")):
            respuestas = {completa(self.assertCerrada(self.cliente(agente=agente, secreto=secreto), ruta))
                          for ruta in ("/no-existe/", "/no-existe", "/cuenta/", "/cuenta", "/calificaciones/1/", "/calificaciones/2/")}
            self.assertEqual(len(respuestas), 1)
            self.assertEqual(respuestas.pop()[:3], completa(Client().get("/no-existe/"))[:3])

    def test_cookie_copiada_en_una_ruta_publica_tambien_se_cierra(self):
        response = self.assertCerrada(self.cliente(agente=FIREFOX, secreto=""), "/cuenta/verificar/")
        self.assertRedirects(response, "/cuenta/ingresar/", fetch_redirect_response=False)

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
               r"ruta=/\S* motivo=(sin_sesion|otro_navegador|cambio_agente|sin_permiso|sesion_invalidada)$")

    def test_una_linea_sin_datos_enviados_y_con_referencia_solo_interna(self):
        self.client.cookies["otra"] = "valor-de-cookie"
        with self.assertLogs("nuam.seguridad") as registro:
            response = self.client.post("/calificaciones/confirmar/?token=parametro-privado",
                                        {"password": "clave-privada", "codigo": "123456"},
                                        HTTP_USER_AGENT="agente-privado")
        self.assertEqual(len(registro.output), 1)
        linea = registro.output[0]
        self.assertRegex(linea, self.FORMATO)
        self.assertIn("ruta=/calificaciones/confirmar/ ", linea)
        self.assertNotContains(response, re.search(r"ref=(\w+)", linea).group(1), status_code=404)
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
                self.assertEqual(self.client.get(f"/cargas/plantilla/x{sucio}motivo=falso/").status_code, 404)
            self.assertEqual(len(registro.output), 1)
            self.assertEqual(len(registro.output[0].splitlines()), 1)
            self.assertRegex(registro.output[0], self.FORMATO)
            self.assertNotIn("\x1b", registro.output[0])

    def test_la_hora_la_agrega_el_formato_del_log(self):
        self.assertIn("%(asctime)s", settings.LOGGING["formatters"]["simple"]["format"])
        self.assertEqual(settings.LOGGING["loggers"]["nuam.seguridad"]["handlers"], ["console"])
