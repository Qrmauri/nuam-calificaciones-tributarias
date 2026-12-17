"""Validadores reutilizables de los formularios.

El navegador limita lo que se escribe (maxlength, inputmode, pattern), pero se
puede saltar; estas validaciones del servidor son las que protegen los datos.
"""
import re
from datetime import date

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

# \A y \Z en vez de ^ y $: con $ un salto de línea final pasaría como válido.
solo_digitos = RegexValidator(r"\A[0-9]+\Z", "Ingresa solo números.", code="solo_digitos")

# Propuesta de desarrollo (opción A), pendiente de validar con nuam: solo una fecha
# mínima para detectar errores de tipeo y sin máximo, para no rechazar dividendos
# anunciados. Se usa en el ingreso manual y, por el mismo formulario, en el CSV.
FECHA_PAGO_MINIMA = date(1990, 1, 1)
ERROR_FECHA_PAGO = "La fecha de pago no puede ser anterior al 01-01-1990."


def validar_fecha_pago(valor):
    if valor is not None and valor < FECHA_PAGO_MINIMA:
        raise ValidationError(ERROR_FECHA_PAGO, code="fecha_pago_minima")

_RUT = re.compile(r"\A([0-9]{1,8})-([0-9K])\Z")


def digito_verificador_rut(cuerpo):
    """Dígito verificador por módulo 11 para el cuerpo numérico del RUT."""
    suma, factor = 0, 2
    for digito in reversed(str(cuerpo)):
        suma += int(digito) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - suma % 11
    return {11: "0", 10: "K"}.get(resto, str(resto))


def validar_rut(valor):
    """RUT sin puntos y con guion, por ejemplo 12345678-5 o 9876543-K.

    Hoy ningún formulario tiene RUT; queda listo para cuando se agregue.
    """
    texto = valor.strip().upper() if isinstance(valor, str) else ""
    coincidencia = _RUT.fullmatch(texto)
    if coincidencia is None:
        raise ValidationError("Escribe el RUT sin puntos y con guion, por ejemplo 12345678-5.", code="rut_formato")
    cuerpo, dv = coincidencia.groups()
    if digito_verificador_rut(int(cuerpo)) != dv:
        raise ValidationError("El dígito verificador del RUT no es válido.", code="rut_dv")


def atributos_entero(digitos, exactos=False):
    """Atributos HTML para un entero escrito como texto: teclado numérico y solo dígitos."""
    patron = f"[0-9]{{{digitos}}}" if exactos else f"[0-9]{{1,{digitos}}}"
    return {"inputmode": "numeric", "pattern": patron, "maxlength": str(digitos),
            "autocomplete": "off", "data-solo-numeros": "1"}


class EnteroEstricto(forms.IntegerField):
    """Entero no negativo escrito solo con dígitos.

    IntegerField de Django acepta "12.0", "+12" o "1_000"; aquí se rechazan antes
    de convertir. Los ceros a la izquierda se aceptan ("007" es 7).
    """

    def __init__(self, *, digitos, exactos=False, **kwargs):
        self.digitos = digitos
        kwargs.setdefault("widget", forms.TextInput(attrs=atributos_entero(digitos, exactos)))
        super().__init__(**kwargs)

    def widget_attrs(self, widget):
        # Sin min/max/step de NumberInput: el campo es de texto con pattern.
        return {k: v for k, v in super().widget_attrs(widget).items() if k not in {"min", "max", "step"}}

    def to_python(self, value):
        if value not in self.empty_values:
            texto = str(value).strip()
            if not texto.isascii() or not texto.isdigit():
                raise ValidationError("Ingresa solo números, sin signos, puntos ni espacios.", code="solo_digitos")
            if len(texto) > self.digitos:
                raise ValidationError(f"Usa como máximo {self.digitos} dígitos.", code="max_digitos")
            value = texto
        return super().to_python(value)
