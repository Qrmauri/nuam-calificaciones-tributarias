"""Cálculo por monto/base y validación RN02 con reglas explícitas del llamador.

La política de redondeo es provisional. Este módulo no define la homologación
tributaria, no guarda datos y no aplica cambios sobre factores editados previamente.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from types import MappingProxyType
from typing import Mapping

from calculo.validation import (
    CONTEXTO,
    FACTORES_BASE,
    OCHO_DECIMALES,
    ErrorFactores,
    decimal_no_negativo,
    esta_vacio,
    numeros_factores,
    verificar_mapa,
)


@dataclass(frozen=True)
class ResultadoFactores:
    factores: Mapping[int, Decimal | None]
    suma_f8_f19: Decimal
    base_calculo: Decimal | None = None


class CalculoFactoresService:
    def validar(self, factores, *, obligatorios):
        numeros = verificar_mapa(factores)
        requeridos = numeros_factores(obligatorios)
        faltantes = requeridos - numeros
        if faltantes:
            raise ErrorFactores("factor_obligatorio", "Falta un factor declarado obligatorio.", factor=min(faltantes))
        # Sin los doce valores no puede certificarse RN02. Nunca sustituir vacíos por cero.
        if not FACTORES_BASE <= numeros:
            raise ErrorFactores("suma_incompleta", "Se requieren F8 a F19 para comprobar la suma.")
        with localcontext(CONTEXTO):
            valores = {}
            for numero in sorted(numeros):
                valor = factores[numero]
                if esta_vacio(valor):
                    if numero in requeridos or numero in FACTORES_BASE:
                        raise ErrorFactores("factor_obligatorio", "El factor requiere un valor explícito.", factor=numero)
                    valores[numero] = None
                    continue
                valor = decimal_no_negativo(valor, numero)
                if valor > 1:
                    raise ErrorFactores("factor_fuera_rango", "El factor no puede superar 1.", factor=numero)
                if valor.as_tuple().exponent < -8:
                    raise ErrorFactores("precision_factor", "El ingreso directo admite como máximo 8 decimales.", factor=numero)
                valores[numero] = valor.quantize(OCHO_DECIMALES)
            suma = sum((valores[numero] for numero in sorted(FACTORES_BASE)), Decimal(0))
            if suma > 1:
                raise ErrorFactores("suma_excedida", f"La suma F8 a F19 es {suma:.8f} y supera 1.")
            return ResultadoFactores(MappingProxyType(valores), suma)

    def calcular(self, montos, *, calculables, obligatorios):
        seleccionados = numeros_factores(calculables)
        requeridos = numeros_factores(obligatorios)
        if not FACTORES_BASE <= seleccionados:
            raise ErrorFactores("configuracion_incompleta", "El cálculo por base debe incluir F8 a F19.")
        if not requeridos <= seleccionados:
            raise ErrorFactores("configuracion_incompleta", "Faltan reglas de cálculo para factores declarados obligatorios.")
        recibidos = verificar_mapa(montos)
        if recibidos - seleccionados:
            raise ErrorFactores("monto_sin_regla", "Hay un monto sin regla de cálculo declarada.", factor=min(recibidos - seleccionados))
        faltantes = seleccionados - recibidos
        if faltantes:
            raise ErrorFactores("monto_obligatorio", "Falta un monto de los factores seleccionados.", factor=min(faltantes))
        with localcontext(CONTEXTO):
            valores = {}
            for numero in sorted(seleccionados):
                if esta_vacio(montos[numero]):
                    raise ErrorFactores("monto_obligatorio", "El monto requiere un valor explícito.", factor=numero)
                valores[numero] = decimal_no_negativo(montos[numero], numero)
            base = sum((valores[numero] for numero in sorted(FACTORES_BASE)), Decimal(0))
            if base == 0:
                raise ErrorFactores("base_cero", "Base de cálculo en cero.")
            factores = {}
            for numero, monto in valores.items():
                if monto > base:
                    raise ErrorFactores("factor_fuera_rango", "El monto produciría un factor mayor que 1.", factor=numero)
                factores[numero] = (monto / base).quantize(OCHO_DECIMALES)
            resultado = self.validar(factores, obligatorios=requeridos)
            return ResultadoFactores(resultado.factores, resultado.suma_f8_f19, base)
