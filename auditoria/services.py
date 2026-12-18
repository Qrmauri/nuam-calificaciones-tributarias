from django.db import connections

from auditoria.models import LogOperacion


class AuditoriaService:
    @staticmethod
    def registrar_cambio(*, calificacion, usuario_id, operacion, solicitud_id, antes, despues):
        if not connections["default"].in_atomic_block or calificacion.corredor_id is None:
            raise RuntimeError("El cambio local y su log requieren la misma transacción Oracle.")
        if operacion not in {"MODIFICA_MANUAL", "ANULA_MANUAL", "REACTIVA_MANUAL"}:
            raise ValueError("Operación manual no permitida.")
        return LogOperacion.objects.using("default").create(usuario_id=usuario_id,
            corredor_id=calificacion.corredor_id, calificacion=calificacion, operacion=operacion,
            solicitud_id=solicitud_id, antes=antes, despues=despues)

    @staticmethod
    def registrar_administrativa(*, usuario_id, entidad, objetivo_id, operacion, antes, despues):
        if not connections["default"].in_atomic_block:
            raise RuntimeError("El cambio administrativo y su log requieren la misma transacción.")
        permitidos = {
            "USUARIO": {"id", "usuario", "rol", "corredor_id", "corredor_nombre", "activo", "version", "credencial",
                        "nombre", "correo", "otp_habilitado", "origen"},
            "CORREDOR": {"id", "nombre", "version"},
            "CONTEXTO": {"corredor_id", "corredor_nombre"},
            "CATALOGO": {"numero", "concepto", "version"},
        }
        for snapshot in (antes, despues):
            if (entidad not in permitidos or not isinstance(snapshot, dict) or set(snapshot) - permitidos[entidad]
                    or any(value is not None and type(value) not in {str, int, bool} for value in snapshot.values())):
                raise ValueError("Snapshot administrativo no permitido; nunca registrar contraseñas, hashes o tokens.")
        return LogOperacion.objects.using("default").create(usuario_id=usuario_id, entidad=entidad,
            objetivo_id=objetivo_id, operacion=operacion, antes=antes, despues=despues)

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
