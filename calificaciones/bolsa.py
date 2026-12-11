"""Fuentes ficticias para demostrar prevalencia; no es sincronización con Bolsa."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid5

from django.db import transaction

from auditoria.models import LogOperacion
from calculo.services import CalculoFactoresService
from calificaciones.models import Calificacion, FactorCalificacion
from calificaciones.snapshots import snapshot_calificacion
from catalogo.factores import ACTIVOS, VERSION_REGLAS
from cuentas.access import Accion
from cuentas.admin_services import _administrador_bloqueado

NAMESPACE = UUID("977e93e6-a757-446e-9c29-0b26285bbe3f")


def crear_fuente_demo(actor, instrumento, f8, f19):
    if instrumento not in {"SIM-A", "SIM-B", "SIM-C"}:
        raise ValueError("Solo se admiten las fuentes ficticias definidas para demostración.")
    request = SimpleNamespace(user=actor, session={"corredor_id": None})
    with transaction.atomic(using="default", durable=True):
        contexto = _administrador_bloqueado(request, Accion.GESTIONAR_FUENTES)
        solicitud = uuid5(NAMESPACE, instrumento)
        existente = Calificacion.objects.filter(solicitud_id=solicitud).first()
        if existente:
            return existente, False
        valores = {n: Decimal(0) for n in ACTIVOS}
        valores.update({8: Decimal(f8), 19: Decimal(f19)})
        resultado = CalculoFactoresService().validar(valores, obligatorios=ACTIVOS)
        item = Calificacion.objects.create(origen="SISTEMA", corredor=None, canal_ingreso="SISTEMA",
            solicitud_id=solicitud, ejercicio=2026, mercado="ACC", instrumento=instrumento,
            fecha_pago=date(2026, 11, 12), secuencia=1, valor_historico=100,
            descripcion=f"Dividendo ficticio de Bolsa {instrumento}", metodo_ingreso="FACTORES",
            suma_f8_f19=resultado.suma_f8_f19, version_reglas=VERSION_REGLAS)
        FactorCalificacion.objects.bulk_create([FactorCalificacion(calificacion=item,
            numero=n, valor=resultado.factores[n]) for n in ACTIVOS])
        LogOperacion.objects.create(usuario_id=contexto.usuario_id, entidad="BOLSA", operacion="ALTA_BOLSA",
            calificacion=item, despues=snapshot_calificacion(item))
        return item, True
