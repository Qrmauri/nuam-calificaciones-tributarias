from django.db import connections

from auditoria.models import LogOperacion


class AuditoriaService:
    @staticmethod
    def registrar_csv(*, calificacion, usuario_id, carga, fila, antes, despues):
        if not connections["default"].in_atomic_block or calificacion.corredor_id != carga.corredor_id:
            raise RuntimeError("La fila y su auditoría requieren la misma transacción y corredor.")
        return LogOperacion.objects.using("default").create(
            usuario_id=usuario_id, corredor_id=calificacion.corredor_id, calificacion=calificacion,
            carga=carga, fila_carga=fila, operacion="ACTUALIZA_CSV" if antes else "ALTA_CSV",
            antes=antes, despues=despues,
        )

    @staticmethod
    def registrar_alta(*, calificacion, usuario_id, snapshot):
        if not connections["default"].in_atomic_block:
            raise RuntimeError("El cambio y su auditoría requieren una misma transacción.")
        return LogOperacion.objects.using("default").create(
            usuario_id=usuario_id, corredor_id=calificacion.corredor_id,
            calificacion=calificacion, operacion="ALTA_MANUAL", antes={}, despues=snapshot,
        )
