"""AuditoriaService: el log se escribe dentro de la transacción del cambio (RN05, RN08)."""

from django.db import transaction

from auditoria.models import LogOperacion


def registrar(usuario, calificacion, operacion, metodo_ingreso, anteriores, nuevos, carga=None):
    # Si no hay transacción abierta, un fallo del log no revertiría el cambio.
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("El log debe registrarse dentro de la transacción del cambio.")
    return LogOperacion.objects.create(
        usuario=usuario,
        corredor_id=calificacion.corredor_id,
        calificacion=calificacion,
        carga=carga,
        operacion=operacion,
        metodo_ingreso=metodo_ingreso or "",
        llave=calificacion.llave(),
        valores_anteriores=anteriores,
        valores_nuevos=nuevos,
    )


def log_visible_para(usuario):
    """HU11 esc. 2: revisión ve su corredor; administrador ve todos."""
    from cuentas.models import Permiso

    if usuario.tiene_permiso(Permiso.VER_LOG_GLOBAL):
        return LogOperacion.objects.all()
    if usuario.tiene_permiso(Permiso.VER_LOG) and usuario.corredor_id:
        return LogOperacion.objects.filter(corredor_id=usuario.corredor_id)
    return LogOperacion.objects.none()
