"""CalificacionService: buscar, ingresar, modificar y anular (RN03, RN04, RN06, RN07).

Reglas transversales:
- El corredor sale siempre de usuario.corredor (la sesión), nunca de la petición.
- Cada cambio y su LogOperacion se confirman en la misma transacción.
- Las filas de Bolsa (origen Sistema) nunca se modifican: se crea una versión local.
"""

import logging
from dataclasses import dataclass, field

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Exists, Max, OuterRef, Q
from django.http import Http404

from auditoria.models import Operacion
from auditoria.services import registrar
from calculo.servicio import validar_factores
from calificaciones.models import (
    SECUENCIA_MANUAL_MINIMA,
    Calificacion,
    CalificacionValor,
    Estado,
    MetodoIngreso,
    Origen,
)
from catalogo.models import NUMEROS_FACTOR
from cuentas.models import Permiso

logger = logging.getLogger("nuam.seguridad")

CAMPOS_EDITABLES = (
    "descripcion",
    "numero_dividendo",
    "tipo_sociedad",
    "valor_historico",
    "acogido_isfut",
    "no_inscrito",
    "factor_actualizacion",
)
CAMPOS_LLAVE_SIN_CORREDOR = ("ejercicio", "mercado", "instrumento", "fecha_pago")


class ConflictoVersion(Exception):
    """Otro usuario guardó primero (control optimista con el campo version)."""


class DatosInvalidos(Exception):
    def __init__(self, errores):
        super().__init__("Datos inválidos.")
        self.errores = errores


@dataclass
class Valores:
    """Factores finales y, si el ingreso fue por montos, montos y factores editados."""

    factores: dict
    metodo: str = MetodoIngreso.FACTORES
    montos: dict = field(default_factory=dict)
    base: object = None
    editados: frozenset = frozenset()


def exigir(usuario, permiso):
    """Valida rol y corredor de la sesión en cada operación (RN07)."""
    if not usuario.tiene_permiso(permiso):
        logger.warning("Acceso denegado: usuario=%s permiso=%s", usuario.pk, permiso)
        raise PermissionDenied("No tiene permiso para esta operación.")
    if permiso != Permiso.VER_LOG_GLOBAL and usuario.rol != "ADMIN" and usuario.corredor_id is None:
        raise PermissionDenied("El usuario no tiene corredor asignado.")


def vigentes_para(usuario):
    """Vista de prevalencia (RN03/HU10 esc. 3): la local vigente oculta la de Bolsa."""
    exigir(usuario, Permiso.CONSULTAR)
    local_misma_llave = Calificacion.objects.filter(
        corredor_id=usuario.corredor_id,
        estado=Estado.VIGENTE,
        ejercicio=OuterRef("ejercicio"),
        mercado=OuterRef("mercado"),
        instrumento=OuterRef("instrumento"),
        fecha_pago=OuterRef("fecha_pago"),
        secuencia=OuterRef("secuencia"),
    )
    return Calificacion.objects.filter(
        Q(corredor_id=usuario.corredor_id, estado=Estado.VIGENTE)
        | Q(corredor__isnull=True, origen=Origen.SISTEMA, estado=Estado.VIGENTE)
        & ~Exists(local_misma_llave)
    )


def buscar(usuario, mercado=None, origen=None, ejercicio=None):
    consulta = vigentes_para(usuario)
    if mercado:
        consulta = consulta.filter(mercado=mercado)
    if origen:
        consulta = consulta.filter(origen=origen)
    if ejercicio:
        consulta = consulta.filter(ejercicio=ejercicio)
    return consulta.prefetch_related("valores")


def obtener_visible(usuario, pk):
    """Detalle dentro del alcance del usuario. Fuera de alcance responde 404 y se registra."""
    try:
        return vigentes_para(usuario).get(pk=pk)
    except Calificacion.DoesNotExist:
        logger.warning("Calificación fuera de alcance: usuario=%s id=%s", usuario.pk, pk)
        raise Http404("Calificación no encontrada.") from None


def texto_decimal(valor):
    """Decimal a texto sin notación científica (str(Decimal("0E-8")) daría "0E-8")."""
    return None if valor is None else format(valor, "f")


def foto(calificacion):
    """Valores serializables para el log (decimales como texto, nunca float)."""
    datos = {
        "estado": calificacion.estado,
        "origen": calificacion.origen,
        "metodo_ingreso": calificacion.metodo_ingreso,
        "version": calificacion.version,
        "base_calculo": texto_decimal(calificacion.base_calculo),
    }
    for nombre in CAMPOS_EDITABLES:
        valor = getattr(calificacion, nombre)
        datos[nombre] = valor if isinstance(valor, (bool, int, str)) else texto_decimal(valor)
    datos["factores"] = {
        str(v.factor_id): texto_decimal(v.valor)
        for v in calificacion.valores.order_by("factor_id")
    }
    montos = {
        str(v.factor_id): texto_decimal(v.monto) for v in calificacion.valores.all() if v.monto is not None
    }
    if montos:
        datos["montos"] = montos
    return datos


def _validar(valores):
    errores = validar_factores(valores.factores)
    if errores:
        raise DatosInvalidos(errores)


def _guardar_valores(calificacion, valores):
    calificacion.valores.all().delete()
    CalificacionValor.objects.bulk_create(
        CalificacionValor(
            calificacion=calificacion,
            factor_id=n,
            valor=valores.factores.get(n),
            monto=valores.montos.get(n),
            editado_manual=n in valores.editados,
        )
        for n in NUMEROS_FACTOR
    )


def _aplicar(calificacion, datos, valores):
    for nombre in CAMPOS_EDITABLES:
        if nombre in datos:
            setattr(calificacion, nombre, datos[nombre])
    calificacion.metodo_ingreso = valores.metodo
    calificacion.base_calculo = valores.base
    calificacion.factores_editados = bool(valores.editados)


def _siguiente_secuencia(corredor_id, datos):
    filtro = {nombre: datos[nombre] for nombre in CAMPOS_LLAVE_SIN_CORREDOR}
    actual = Calificacion.objects.filter(corredor_id=corredor_id, **filtro).aggregate(m=Max("secuencia"))["m"]
    return max(SECUENCIA_MANUAL_MINIMA, (actual or 0) + 1)


def ingresar(usuario, datos, valores):
    """HU02–HU04: alta manual con secuencia > 10.000 y log en la misma transacción."""
    exigir(usuario, Permiso.INGRESAR)
    _validar(valores)
    for intento in range(2):
        try:
            with transaction.atomic():
                calificacion = Calificacion(
                    corredor_id=usuario.corredor_id,
                    origen=Origen.MANUAL,
                    secuencia=_siguiente_secuencia(usuario.corredor_id, datos),
                    **{nombre: datos[nombre] for nombre in CAMPOS_LLAVE_SIN_CORREDOR},
                )
                _aplicar(calificacion, datos, valores)
                calificacion.save()
                _guardar_valores(calificacion, valores)
                registrar(usuario, calificacion, Operacion.INGRESO, valores.metodo, None, foto(calificacion))
                return calificacion
        except IntegrityError:
            # Dos altas simultáneas pudieron tomar la misma secuencia: se reintenta una vez.
            if intento == 1:
                raise
    raise AssertionError("inalcanzable")


def modificar(usuario, pk, version, datos, valores):
    """HU05: corrige una versión visible. Si es de Bolsa, crea o reactiva la local (RN03/RN04)."""
    exigir(usuario, Permiso.MODIFICAR)
    _validar(valores)
    with transaction.atomic():
        visible = obtener_visible(usuario, pk)
        if visible.version != version:
            raise ConflictoVersion()
        if visible.es_local:
            # select_for_update + filtro por version: el segundo guardado concurrente falla.
            calificacion = (
                Calificacion.objects.select_for_update()
                .filter(pk=visible.pk, corredor_id=usuario.corredor_id, version=version)
                .first()
            )
            if calificacion is None:
                raise ConflictoVersion()
            anteriores = foto(calificacion)
            calificacion.origen = Origen.MANUAL
        else:
            llave = {nombre: getattr(visible, nombre) for nombre in CAMPOS_LLAVE_SIN_CORREDOR}
            llave["secuencia"] = visible.secuencia
            calificacion = (
                Calificacion.objects.select_for_update()
                .filter(corredor_id=usuario.corredor_id, **llave)
                .first()
            )
            if calificacion is None:
                calificacion = Calificacion(corredor_id=usuario.corredor_id, origen=Origen.MANUAL, **llave)
                for nombre in CAMPOS_EDITABLES:
                    setattr(calificacion, nombre, getattr(visible, nombre))
                anteriores = foto(visible)
            else:
                anteriores = foto(calificacion)
                calificacion.origen = Origen.MANUAL
                calificacion.estado = Estado.VIGENTE
        if calificacion.pk:
            calificacion.version += 1
        _aplicar(calificacion, datos, valores)
        calificacion.save()
        _guardar_valores(calificacion, valores)
        registrar(usuario, calificacion, Operacion.MODIFICACION, valores.metodo, anteriores, foto(calificacion))
        return calificacion


@dataclass
class ResultadoAnulacion:
    calificacion: Calificacion
    vuelve_bolsa: bool


def anular(usuario, pk, version):
    """HU06: anula solo versiones locales del corredor; nunca la de Bolsa (D06)."""
    exigir(usuario, Permiso.ANULAR)
    with transaction.atomic():
        calificacion = (
            Calificacion.objects.select_for_update()
            .filter(pk=pk, corredor_id=usuario.corredor_id, estado=Estado.VIGENTE)
            .first()
        )
        if calificacion is None:
            visible = vigentes_para(usuario).filter(pk=pk).exists()
            if visible:
                raise PermissionDenied("Las calificaciones de Bolsa no se pueden anular desde el mantenedor.")
            logger.warning("Anulación fuera de alcance: usuario=%s id=%s", usuario.pk, pk)
            raise Http404("Calificación no encontrada.")
        if calificacion.version != version:
            raise ConflictoVersion()
        anteriores = foto(calificacion)
        calificacion.estado = Estado.ANULADA
        calificacion.version += 1
        calificacion.save(update_fields=["estado", "version", "actualizado_en"])
        nuevos = {"estado": Estado.ANULADA, "version": calificacion.version}
        registrar(usuario, calificacion, Operacion.ANULACION, calificacion.metodo_ingreso, anteriores, nuevos)
        vuelve_bolsa = existe_bolsa(calificacion)
        return ResultadoAnulacion(calificacion, vuelve_bolsa)


def existe_bolsa(calificacion):
    llave = {nombre: getattr(calificacion, nombre) for nombre in CAMPOS_LLAVE_SIN_CORREDOR}
    return Calificacion.objects.filter(
        corredor__isnull=True, origen=Origen.SISTEMA, estado=Estado.VIGENTE, secuencia=calificacion.secuencia, **llave
    ).exists()


def historial(usuario, calificacion):
    """HU13 esc. 2: versiones según el log, dentro del alcance del usuario."""
    exigir(usuario, Permiso.CONSULTAR)
    return calificacion.log.filter(corredor_id=usuario.corredor_id).select_related("usuario")


def aplicar_fila_carga(usuario, carga, datos, factores):
    """HU09: actualiza la versión local con la misma llave o la crea. Una transacción
    por fila, con su log (RN08). Si solo existe la de Bolsa, se crea la local (RN03).
    Devuelve "CREADA" o "ACTUALIZADA"."""
    exigir(usuario, Permiso.CARGAR)
    valores = Valores(factores=factores)
    _validar(valores)
    llave = {nombre: datos[nombre] for nombre in CAMPOS_LLAVE_SIN_CORREDOR}
    with transaction.atomic():
        calificacion = (
            Calificacion.objects.select_for_update()
            .filter(corredor_id=usuario.corredor_id, secuencia=datos["secuencia"], **llave)
            .first()
        )
        if calificacion is None:
            calificacion = Calificacion(
                corredor_id=usuario.corredor_id, origen=Origen.ARCHIVO, secuencia=datos["secuencia"], **llave
            )
            anteriores, operacion, resultado = None, Operacion.INGRESO, "CREADA"
        else:
            anteriores, operacion, resultado = foto(calificacion), Operacion.MODIFICACION, "ACTUALIZADA"
            calificacion.version += 1
            calificacion.estado = Estado.VIGENTE
            calificacion.origen = Origen.ARCHIVO
        _aplicar(calificacion, datos, valores)
        calificacion.save()
        _guardar_valores(calificacion, valores)
        registrar(usuario, calificacion, operacion, MetodoIngreso.FACTORES, anteriores, foto(calificacion), carga=carga)
        return resultado


def existe_local(corredor_id, datos):
    llave = {nombre: datos[nombre] for nombre in CAMPOS_LLAVE_SIN_CORREDOR}
    return Calificacion.objects.filter(corredor_id=corredor_id, secuencia=datos["secuencia"], **llave).exists()
