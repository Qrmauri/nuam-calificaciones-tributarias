"""Autorización de negocio sin elevación implícita por is_staff/is_superuser."""

from dataclasses import dataclass
from enum import StrEnum

from django.core.exceptions import PermissionDenied
from django.db import connections

from cuentas.models import Usuario

CORREDOR_SESSION_KEY = "corredor_id"


class Accion(StrEnum):
    CONSULTAR = "consultar"
    INGRESAR = "ingresar"
    CARGAR = "cargar"
    MODIFICAR = "modificar"
    ANULAR = "anular"
    HISTORICO = "historico"
    LOG_LOCAL = "log_local"
    LOG_GLOBAL = "log_global"
    GESTIONAR_USUARIOS = "gestionar_usuarios"
    GESTIONAR_CORREDORES = "gestionar_corredores"
    SELECCIONAR_CORREDOR = "seleccionar_corredor"
    GESTIONAR_CATALOGO = "gestionar_catalogo"
    GESTIONAR_FUENTES = "gestionar_fuentes"


# Fase 5: CARGAR incluye crear/actualizar CSV del propio corredor, autorizado por el usuario.
PERMISOS = {
    Usuario.Rol.OPERADOR: frozenset({Accion.CONSULTAR, Accion.INGRESAR, Accion.CARGAR, Accion.HISTORICO}),
    Usuario.Rol.REVISION: frozenset(
        {Accion.CONSULTAR, Accion.MODIFICAR, Accion.ANULAR, Accion.HISTORICO, Accion.LOG_LOCAL}
    ),
    Usuario.Rol.ADMIN: frozenset({Accion.CONSULTAR, Accion.INGRESAR, Accion.CARGAR, Accion.LOG_GLOBAL,
                                 Accion.MODIFICAR, Accion.ANULAR, Accion.HISTORICO,
                                 Accion.GESTIONAR_CATALOGO, Accion.GESTIONAR_FUENTES,
                                 Accion.GESTIONAR_USUARIOS, Accion.GESTIONAR_CORREDORES, Accion.SELECCIONAR_CORREDOR}),
}


@dataclass(frozen=True)
class ContextoAcceso:
    usuario_id: int
    rol: str
    corredor_id: int | None

    def permite(self, accion):
        return accion in PERMISOS.get(self.rol, frozenset())

    def exigir(self, accion):
        if not self.permite(accion):
            raise PermissionDenied("Operación no autorizada.")


def contexto_de_sesion(request):
    user = request.user
    if not user.is_authenticated or not user.is_active or user.rol not in PERMISOS:
        raise PermissionDenied("Sesión no autorizada.")
    if CORREDOR_SESSION_KEY not in request.session:
        raise PermissionDenied("Falta el contexto de corredor de la sesión.")
    corredor_id = request.session[CORREDOR_SESSION_KEY]
    if user.rol == Usuario.Rol.ADMIN:
        # Solo el selector ADMIN validado puede fijar este contexto de operación.
        valid = user.corredor_id is None and (corredor_id is None or (type(corredor_id) is int and corredor_id > 0))
    else:
        valid = type(corredor_id) is int and corredor_id == user.corredor_id
    if not valid:
        raise PermissionDenied("El contexto de sesión cambió; inicia sesión nuevamente.")
    return ContextoAcceso(user.pk, user.rol, corredor_id)


def corredor_de_sesion(request):
    contexto = contexto_de_sesion(request)
    if contexto.corredor_id is None:
        raise PermissionDenied("Esta operación requiere un corredor local.")
    return contexto.corredor_id


def filtrar_por_corredor(queryset, request):
    """Para modelos con FK corredor. Nunca recibe el corredor como argumento."""
    return queryset.filter(corredor_id=corredor_de_sesion(request))


def actor_operativo_bloqueado(request, accion):
    """Revalida cuenta y versión al escribir; ADMIN usa el corredor de su sesión."""
    contexto = contexto_de_sesion(request)
    contexto.exigir(accion)
    corredor_de_sesion(request)
    if not connections["default"].in_atomic_block:
        raise RuntimeError("La comprobación del actor requiere la transacción de escritura.")
    try:
        actor = Usuario.objects.using("default").select_for_update().get(pk=contexto.usuario_id)
    except Usuario.DoesNotExist as error:
        raise PermissionDenied("La cuenta ya no está disponible.") from error
    mismo_rol = actor.rol == contexto.rol and accion in PERMISOS.get(actor.rol, ())
    mismo_ambito = actor.corredor_id is None if actor.rol == Usuario.Rol.ADMIN else actor.corredor_id == contexto.corredor_id
    if not actor.is_active or not mismo_rol or not mismo_ambito or actor.version_acceso != request.user.version_acceso:
        raise PermissionDenied("La cuenta cambió. Inicia sesión nuevamente.")
    return contexto
