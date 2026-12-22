"""Páginas de error, cabecera, Mi cuenta y destino tras el ingreso; sin base de datos."""
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.messages import get_messages
from django.contrib.messages.storage.cookie import CookieStorage
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import Client, RequestFactory, SimpleTestCase, override_settings
from django.urls import URLPattern, get_resolver, reverse

from cuentas.access import PERMISOS, Accion
from cuentas.models import Corredor, Usuario
from cuentas.views import DESCRIPCION_PERMISOS, RUTAS_SOLO_POST, IngresoView
from tests.navegador import ligar_cliente


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class PaginasConSesionTests(SimpleTestCase):
    """SimpleTestCase rechaza cualquier consulta: las páginas no deben necesitar ninguna."""

    def entrar(self, rol="OPERADOR", corredor=True, **opciones):
        local = Corredor(pk=7, nombre="Corredor Ficticio Siete") if corredor else None
        user = Usuario(pk=10, username="persona", rol=rol, corredor=local)
        parche = patch("django.contrib.auth.get_user", return_value=user)
        parche.start()
        self.addCleanup(parche.stop)
        client = Client(**opciones)
        self.fijar_corredor(client, local.pk if local else None)
        return client

    def fijar_corredor(self, client, corredor_id):
        session = client.session
        session["corredor_id"] = corredor_id
        ligar_cliente(client, session)
        session.save()
        # Con sesiones firmadas, la cookie es el contenido: cambia en cada guardado.
        client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key

    def test_local_roles_see_their_corredor_in_header(self):
        for rol in ("OPERADOR", "REVISION"):
            response = self.entrar(rol).get("/no-existe/")
            self.assertContains(response, "<span>Corredor: Corredor Ficticio Siete</span>", status_code=404)

    def test_global_admin_header_has_no_local_corredor(self):
        response = self.entrar("ADMIN", corredor=False).get("/no-existe/")
        self.assertNotContains(response, "<span>Corredor:", status_code=404)
        self.assertContains(response, "Administración global", status_code=404)

    def test_not_found_keeps_menu_and_does_not_tell_if_record_exists(self):
        client = self.entrar()
        paginas = []
        with patch("calificaciones.views.get_object_or_404", side_effect=Http404("de otro corredor")):
            paginas.append(client.get(reverse("calificaciones:detalle", args=[1])))
        paginas.append(client.get("/no-existe/"))
        for page in paginas:
            self.assertContains(page, "No encontramos lo que buscas", status_code=404)
            self.assertContains(page, 'aria-label="Principal"', status_code=404)
            self.assertNotContains(page, "de otro corredor", status_code=404)

    def test_forbidden_is_in_spanish_with_a_way_out(self):
        response = self.entrar().get(reverse("cuentas:administracion"))
        self.assertContains(response, "No tienes acceso a esta página", status_code=403)
        self.assertContains(response, reverse("calificaciones:listado"), status_code=403)
        self.assertNotContains(response, "elige un corredor", status_code=403)

    def test_admin_without_corredor_is_told_to_choose_one(self):
        response = self.entrar("ADMIN", corredor=False).post(reverse("calificaciones:nuevo"))
        self.assertContains(response, "elige un corredor", status_code=403)

    def test_csrf_rejection_uses_application_design(self):
        response = self.entrar(enforce_csrf_checks=True).post(reverse("calificaciones:confirmar"))
        self.assertContains(response, "No se guardó ningún cambio", status_code=403)
        self.assertContains(response, 'aria-label="Principal"', status_code=403)

    def test_account_page_describes_permissions_without_internal_names(self):
        client = self.entrar()
        with patch("cuentas.views.Corredor.objects.get", return_value=Corredor(pk=7, nombre="Corredor Ficticio Siete")):
            response = client.get(reverse("cuentas:cuenta"))
        self.assertContains(response, "<h1>Mi cuenta</h1>", html=True)
        self.assertContains(response, "<li>Cargar archivos CSV</li>", html=True)
        self.assertNotContains(response, "<li>cargar</li>", html=True)
        self.assertNotContains(response, "Modificar calificaciones")
        self.assertNotContains(response, reverse("cuentas:mi-corredor"))

    def test_invalidated_session_is_denied_without_telling_why(self):
        client = self.entrar()
        self.fijar_corredor(client, 8)
        response = client.get(reverse("cuentas:cuenta"))
        self.assertContains(response, "Acceso denegado", status_code=403)
        self.assertContains(response, "Iniciar sesión", status_code=403)
        self.assertNotContains(response, "datos de tu cuenta", status_code=403)
        self.assertNotContains(response, "persona", status_code=403)


class PaginasSinSesionTests(SimpleTestCase):
    def test_anonymous_not_found_and_csrf_offer_login(self):
        for response in (self.client.get("/no-existe/"),
                         Client(enforce_csrf_checks=True).post(reverse("cuentas:ingresar"), {})):
            self.assertIn(response.status_code, (403, 404))
            self.assertContains(response, "Iniciar sesión", status_code=response.status_code)
            self.assertNotContains(response, 'aria-label="Principal"', status_code=response.status_code)

    def test_server_error_is_a_fixed_page(self):
        client = Client(raise_request_exception=False)
        with patch("cuentas.views.IngresoView.get_context_data", side_effect=RuntimeError("detalle interno")), \
                patch("cuentas.context_processors.administracion", side_effect=RuntimeError), \
                self.assertLogs("django.request", "ERROR"):
            response = client.get(reverse("cuentas:ingresar"))
        self.assertContains(response, "Algo falló en el sistema", status_code=500)
        self.assertNotContains(response, "detalle interno", status_code=500)

    def test_forbidden_handler_does_not_show_internal_reason(self):
        with patch("cuentas.views.IngresoView.get_context_data", side_effect=PermissionDenied("motivo interno")):
            response = self.client.get(reverse("cuentas:ingresar"))
        self.assertNotContains(response, "motivo interno", status_code=403)

    def test_every_permission_has_a_description_except_the_one_without_screen(self):
        todos = frozenset().union(*PERMISOS.values())
        self.assertEqual(todos - set(DESCRIPCION_PERMISOS), {Accion.GESTIONAR_FUENTES})


def _rutas(patrones, prefijo=""):
    for patron in patrones:
        if isinstance(patron, URLPattern):
            yield f"{prefijo}{patron.name}", patron.callback
        else:
            yield from _rutas(patron.url_patterns, f"{patron.namespace}:" if patron.namespace else prefijo)


def _metodos(view):
    """Métodos que admite una vista decorada con require_http_methods, o None si no los limita."""
    while view is not None:
        for nombre, celda in zip(view.__code__.co_freevars, view.__closure__ or ()):
            if nombre == "request_method_list":
                return set(celda.cell_contents)
        view = getattr(view, "__wrapped__", None)


class DestinoTrasIngresoTests(SimpleTestCase):
    def ingresar(self, destino):
        request = RequestFactory().post(reverse("cuentas:ingresar"), {"next": destino})
        request.session = {}
        request._messages = CookieStorage(request)
        view = IngresoView()
        view.setup(request)
        form = Mock()
        form.get_user.return_value = Usuario(pk=1, username="a", rol="OPERADOR", corredor_id=7)
        with patch("cuentas.views.auth_login"):
            response = view.form_valid(form)
        return response.url, [str(m) for m in get_messages(request)]

    def test_post_only_destination_goes_to_module_list_with_notice(self):
        uuid = "00000000-0000-0000-0000-000000000001"
        casos = {reverse("calificaciones:confirmar"): "calificaciones:listado",
                 reverse("calificaciones:ajustar-ingreso") + "?a=1": "calificaciones:listado",
                 reverse("calificaciones:confirmar-modificacion", args=[3]): "calificaciones:listado",
                 reverse("cargas:confirmar", args=[uuid]): "cargas:listado",
                 reverse("cargas:cancelar", args=[uuid]): "cargas:listado"}
        for destino, esperado in casos.items():
            with self.subTest(destino=destino):
                url, avisos = self.ingresar(destino)
                self.assertEqual(url, reverse(esperado))
                self.assertEqual(len(avisos), 1)
                self.assertIn("no se confirmó", avisos[0])

    def test_other_destinations_are_unchanged_and_external_ones_rejected(self):
        for destino in (reverse("calificaciones:nuevo"), reverse("calificaciones:listado") + "?page=2", "/no-existe/"):
            self.assertEqual(self.ingresar(destino), (destino, []))
        for destino in ("https://externo.invalid/calificaciones/confirmar/", "//externo.invalid/calificaciones/confirmar/",
                        "javascript:alert(1)", ""):
            self.assertEqual(self.ingresar(destino), (reverse("cuentas:cuenta"), []))

    def test_list_of_post_only_routes_is_complete(self):
        solo_post = {nombre for nombre, view in _rutas(get_resolver().url_patterns)
                     if _metodos(view) == {"POST"}}
        self.assertEqual(solo_post, RUTAS_SOLO_POST)
