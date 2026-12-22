"""Control de acceso: denegación por defecto y sesión ligada al navegador.

Una ruta interna solo se atiende con una sesión autenticada en el mismo navegador
que ingresó. Lo que no esté en RUTAS_PUBLICAS nace protegido. A quien no tiene
sesión se le responde el mismo 404 de una dirección inexistente, para no confirmar
que algo existe. Ver docs/SEGURIDAD.md.
"""
import logging
import secrets
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.views import redirect_to_login
from django.dispatch import receiver
from django.shortcuts import render
from django.urls import Resolver404, resolve
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.debug import sensitive_variables
from django.views.defaults import page_not_found

logger = logging.getLogger("nuam.seguridad")

# Los estáticos no pasan por aquí: los sirve WhiteNoise antes de este middleware.
RUTAS_PUBLICAS = frozenset({
    "portada", "health-live",
    "login", "cuentas:ingresar",
    "cuentas:verificar-otp", "cuentas:reenviar-otp", "cuentas:verificar-autenticador",
    "logout", "cuentas:salir",
})
COOKIE_NAVEGADOR = "nuam_navegador"
RUTA_INEXISTENTE = "/-/"  # Nunca debe existir en urls.py; una prueba lo comprueba.
HUELLA_SECRETO = "navegador_secreto"
HUELLA_AGENTE = "navegador_agente"


def _huella(uso, valor):
    return salted_hmac(f"nuam.navegador.{uso}", valor, algorithm="sha256").hexdigest()


@sensitive_variables()
def ligar(session, agente):
    """Guarda en la sesión solo las huellas y devuelve el secreto para la cookie."""
    secreto = secrets.token_urlsafe(32)
    session[HUELLA_SECRETO] = _huella("secreto", secreto)
    session[HUELLA_AGENTE] = _huella("agente", agente)
    return secreto


@sensitive_variables()
def _mismo_secreto(request):
    return constant_time_compare(
        request.session.get(HUELLA_SECRETO, ""), _huella("secreto", request.COOKIES.get(COOKIE_NAVEGADOR, "")))


def _mismo_agente(request):
    return constant_time_compare(
        request.session.get(HUELLA_AGENTE, ""), _huella("agente", request.headers.get("User-Agent", "")))


@receiver(user_logged_in, dispatch_uid="nuam.navegador.ligar")
def ligar_al_ingresar(sender, request, user, **kwargs):
    """Todo login() pasa por aquí: contraseña, código por correo y autenticador."""
    request.secreto_navegador = ligar(request.session, request.headers.get("User-Agent", ""))


def registrar(request, motivo, usuario=""):
    """Una línea por rechazo en el log del servidor. Devuelve su referencia."""
    referencia = secrets.token_hex(4).upper()
    # quote() deja la ruta y el usuario en una sola línea y sin espacios: no se pueden inventar registros.
    logger.warning("acceso_denegado ref=%s usuario=%s metodo=%s ruta=%s motivo=%s", referencia,
                   quote(usuario, safe="@+") or "-", quote(request.method or "", safe=""),
                   quote(request.path, safe="/"), motivo)
    return referencia


def prohibido(request, exception=None):
    """handler403: rol sin permiso, o sesión cerrada porque cambió la cuenta."""
    user = getattr(request, "user", None)
    autenticado = user is not None and user.is_authenticated
    usuario = user.get_username() if autenticado else getattr(request, "usuario_inicial", "")
    referencia = registrar(request, "sin_permiso" if autenticado else "sesion_invalidada", usuario)
    response = render(request, "403.html", {"referencia": referencia}, status=403)
    response["Cache-Control"] = "no-store"
    return response


def no_encontrado(request, exception):
    """handler404: la única página 404, exista o no lo que se pidió."""
    response = page_not_found(request, exception)
    response["Cache-Control"] = "no-store"
    return response


def _ruta(direccion):
    """La ruta de urls.py, también si le falta la barra final; None si no existe."""
    for candidata in (direccion, f"{direccion}/"):
        try:
            return resolve(candidata)
        except Resolver404:
            pass
    return None


class ControlAccesoMiddleware:
    """Va justo después de AuthenticationMiddleware: nada usa la cuenta antes de comprobar el navegador."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self._comprobar(request) or self.get_response(request)
        self._actualizar_cookie(request, response)
        return response

    def _comprobar(self, request):
        """Deja pasar, lleva al ingreso o convierte la solicitud en una dirección inexistente."""
        copiada = False
        if request.user.is_authenticated:
            request.usuario_inicial = request.user.get_username()
            if HUELLA_SECRETO not in request.session:
                # Sesión anterior a este control: no se puede comprobar, así que se vuelve a ingresar.
                logout(request)
            elif _mismo_secreto(request):
                if _mismo_agente(request):
                    return None
                # Quien ingresó activó la vista de tablet o actualizó su navegador: vuelve a ingresar.
                logout(request)
                registrar(request, "cambio_agente", request.usuario_inicial)
            else:
                copiada = True
                logout(request)
                registrar(request, "otro_navegador", request.usuario_inicial)
        ruta = _ruta(request.path_info)
        if ruta and ruta.view_name in RUTAS_PUBLICAS:
            return None
        if request.COOKIES.get(settings.SESSION_COOKIE_NAME) and not copiada:
            # Había una sesión y venció, se cerró o espera su código. Aplica también a las
            # direcciones inexistentes: así una cookie inventada no sirve para distinguirlas.
            return redirect_to_login(request.get_full_path())
        if ruta and not copiada:
            registrar(request, "sin_sesion")
        # Sigue el camino de cualquier 404: mismos middlewares, página, cabeceras y cookies.
        request.path_info = RUTA_INEXISTENTE
        return None

    def _actualizar_cookie(self, request, response):
        ambito = {"path": settings.SESSION_COOKIE_PATH, "domain": settings.SESSION_COOKIE_DOMAIN,
                  "samesite": settings.SESSION_COOKIE_SAMESITE}
        secreto = getattr(request, "secreto_navegador", None)
        if secreto and request.user.is_authenticated:
            response.set_cookie(COOKIE_NAVEGADOR, secreto, httponly=True,
                                secure=settings.SESSION_COOKIE_SECURE, **ambito)
        elif COOKIE_NAVEGADOR in request.COOKIES and not request.user.is_authenticated:
            response.delete_cookie(COOKIE_NAVEGADOR, **ambito)
