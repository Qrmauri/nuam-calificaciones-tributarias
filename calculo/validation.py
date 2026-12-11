"""Validaciones numéricas compartidas; sin Django, Oracle ni punto flotante binario."""

import re
from collections.abc import Mapping
from decimal import Context, Decimal, DivisionByZero, InvalidOperation, Overflow, ROUND_HALF_UP

FACTORES = frozenset(range(8, 38))
FACTORES_BASE = frozenset(range(8, 20))
OCHO_DECIMALES = Decimal("0.00000001")
# Límites técnicos de entrada, no un diccionario de datos tributarios aprobado.
MAX_DIGITOS = 256
CONTEXTO = Context(
    prec=1024, rounding=ROUND_HALF_UP, Emin=-2048, Emax=2048,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)
NUMERO_PLANO = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


class ErrorFactores(ValueError):
    def __init__(self, codigo, mensaje, *, factor=None):
        self.codigo = codigo
        self.factor = factor
        super().__init__(mensaje)


def numeros_factores(numeros):
    resultado = set()
    try:
        for numero in numeros:
            if type(numero) is not int or numero not in FACTORES:
                raise ErrorFactores("factor_desconocido", "Los factores deben identificarse con enteros de 8 a 37.")
            resultado.add(numero)
    except TypeError as exc:
        raise ErrorFactores("configuracion_invalida", "Indique una colección de números de factor.") from exc
    return frozenset(resultado)


def verificar_mapa(valores):
    if not isinstance(valores, Mapping):
        raise ErrorFactores("entrada_invalida", "Los valores deben asociarse a su número de factor.")
    return numeros_factores(valores)


def decimal_no_negativo(valor, numero):
    if isinstance(valor, Decimal):
        decimal = valor
    elif type(valor) is int:
        if valor.bit_length() > MAX_DIGITOS * 4:
            raise ErrorFactores("limite_tecnico", "El número excede el límite técnico de entrada.", factor=numero)
        decimal = Decimal(valor)
    elif isinstance(valor, str):
        texto = valor.strip()
        if len(texto) > MAX_DIGITOS:
            raise ErrorFactores("limite_tecnico", "El número excede el límite técnico de entrada.", factor=numero)
        if NUMERO_PLANO.fullmatch(texto) is None:
            raise ErrorFactores("numero_invalido", "Use un número decimal con punto, sin separadores de miles.", factor=numero)
        decimal = Decimal(texto)
    else:
        raise ErrorFactores("tipo_invalido", "Use Decimal, texto decimal o un entero; no float ni booleanos.", factor=numero)
    if not decimal.is_finite():
        raise ErrorFactores("numero_no_finito", "El número debe ser finito.", factor=numero)
    partes = decimal.as_tuple()
    if len(partes.digits) > MAX_DIGITOS or abs(partes.exponent) > MAX_DIGITOS:
        raise ErrorFactores("limite_tecnico", "El número excede el límite técnico de entrada.", factor=numero)
    if decimal < 0:
        raise ErrorFactores("numero_negativo", "El valor no puede ser negativo.", factor=numero)
    return decimal.copy_abs() if decimal == 0 else decimal


def esta_vacio(valor):
    return valor is None or (isinstance(valor, str) and not valor.strip())
