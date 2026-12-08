"""Autorización de negocio sin elevación implícita por is_staff/is_superuser."""

from dataclasses import dataclass
from enum import StrEnum

from django.core.exceptions import PermissionDenied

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


# Fase 5: CARGAR incluye crear/actualizar CSV del propio corredor, autorizado por el usuario.
PERMISOS = {
    Usuario.Rol.OPERADOR: frozenset({Accion.CONSULTAR, Accion.INGRESAR, Accion.CARGAR}),
    Usuario.Rol.REVISION: frozenset(
        {Accion.CONSULTAR, Accion.MODIFICAR, Accion.ANULAR, Accion.HISTORICO, Accion.LOG_LOCAL}
    ),
    Usuario.Rol.ADMIN: frozenset({Accion.LOG_GLOBAL}),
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
        valid = corredor_id is None and user.corredor_id is None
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
