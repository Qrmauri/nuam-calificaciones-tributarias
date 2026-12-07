from django.db import connections

from auditoria.models import LogOperacion


class AuditoriaService:
    @staticmethod
    def registrar_alta(*, calificacion, usuario_id, snapshot):
        if not connections["default"].in_atomic_block:
            raise RuntimeError("El cambio y su auditoría requieren una misma transacción.")
        return LogOperacion.objects.using("default").create(
            usuario_id=usuario_id, corredor_id=calificacion.corredor_id,
            calificacion=calificacion, operacion="ALTA_MANUAL", antes={}, despues=snapshot,
        )
