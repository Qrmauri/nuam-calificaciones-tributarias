from cuentas.models import MATRIZ_PERMISOS


def permisos(request):
    """Permisos del rol para mostrar solo las acciones que corresponden (la autorización real va en el servidor)."""
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {"permisos": set()}
    return {"permisos": MATRIZ_PERMISOS.get(usuario.rol, set()) if usuario.is_active else set()}
