from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from calculo.services import CalculoFactoresService, ResultadoFactores
from calculo.validation import ErrorFactores, decimal_no_negativo
from catalogo.factores import ACTIVOS, CATALOGO, MERCADOS, PENDIENTES
from config.validadores import EnteroEstricto


MENSAJE_FECHA_FUTURA = "La fecha de pago no puede ser posterior a hoy"


class DecimalEstricto(forms.DecimalField):
    """Rechaza float, exponentes y separadores ambiguos antes del parser Django."""
    def to_python(self, value):
        if value not in self.empty_values:
            try:
                value = decimal_no_negativo(value, None)
            except ErrorFactores as error:
                raise ValidationError(str(error), code=error.codigo) from error
        return super().to_python(value)

    def widget_attrs(self, widget):
        attrs = super().widget_attrs(widget)
        if self.max_digits is not None:
            # Enteros + punto + decimales; con un solo entero cabe el "0" inicial (0.12345678).
            attrs["maxlength"] = str(self.max_digits + 1)
        attrs.setdefault("inputmode", "decimal")
        return attrs


class IngresoManualForm(forms.Form):
    modo = forms.ChoiceField(label="Forma de ingreso", choices=(("MONTOS", "Montos"), ("FACTORES", "Factores directos")))
    mercado = forms.ChoiceField(label="Mercado", choices=MERCADOS)
    ejercicio = EnteroEstricto(label="Ejercicio", digitos=4, exactos=True, min_value=1000, max_value=9999)
    instrumento = forms.CharField(label="Instrumento", max_length=50)
    fecha_pago = forms.DateField(label="Fecha de pago", input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    valor_historico = EnteroEstricto(label="Valor histórico", digitos=10, min_value=0, max_value=9999999999)
    descripcion = forms.CharField(label="Descripción", max_length=200)
    numero_dividendo = EnteroEstricto(label="Número de dividendo", digitos=10, min_value=0, max_value=9999999999, initial=0, required=False)
    factor_actualizacion = DecimalEstricto(label="Factor de actualización", min_value=0, max_digits=18, decimal_places=8, initial=Decimal(0), required=False)
    acogido_isfut = forms.BooleanField(label="Acogido a ISFUT", required=False)
    no_inscrito = forms.BooleanField(label="Instrumento no inscrito", required=False)
    tipo_sociedad = forms.ChoiceField(label="Tipo de sociedad", choices=(("", "Sin especificar"), ("A", "A"), ("C", "C")), required=False)
    aplicar_ajustes = forms.BooleanField(required=False, widget=forms.HiddenInput)
    confirmar_recalculo = forms.BooleanField(label="Descartar los ajustes y recalcular los factores desde los montos", required=False)

    def __init__(self, data=None, *args, modo="MONTOS", registro_existente=False, **kwargs):
        """registro_existente: modificación de algo ya guardado. Su fecha es parte de la llave y no se
        puede cambiar (lo comprueba calificaciones/changes.py), así que no se le aplica el tope de hoy."""
        super().__init__(data, *args, **kwargs)
        self.registro_existente = registro_existente
        if not registro_existente:
            self.fields["fecha_pago"].widget.attrs["max"] = timezone.localdate().isoformat()
        self.modo_ingreso = data.get("modo", modo) if data is not None else modo
        self.initial.setdefault("modo", self.modo_ingreso)
        self.ajustados = frozenset()
        for numero, concepto in CATALOGO:
            if numero in ACTIVOS:
                self.fields[f"f{numero}"] = DecimalEstricto(
                    label=f"F{numero} · {concepto}", min_value=0,
                    max_value=Decimal(1) if self.modo_ingreso == "FACTORES" else None,
                    max_digits=9 if self.modo_ingreso == "FACTORES" else 18,
                    decimal_places=8 if self.modo_ingreso == "FACTORES" else 2,
                    widget=forms.NumberInput(attrs={"step": "0.00000001" if self.modo_ingreso == "FACTORES" else "0.01", "inputmode": "decimal"}),
                )
                if self.modo_ingreso == "MONTOS":
                    self.fields[f"ajuste_f{numero}"] = DecimalEstricto(required=False, min_value=0,
                        max_value=1, max_digits=9, decimal_places=8, widget=forms.HiddenInput)
        for name, field in self.fields.items():
            if name != "acogido_isfut":
                field.widget.attrs["aria-describedby"] = f"{self[name].auto_id}_error"

    def clean_fecha_pago(self):
        fecha = self.cleaned_data["fecha_pago"]
        if not self.registro_existente and fecha > timezone.localdate():
            raise ValidationError(MENSAJE_FECHA_FUTURA, code="fecha_futura")
        return fecha

    @property
    def identificacion(self):
        return [self[name] for name in self.fields if name not in {"aplicar_ajustes", "confirmar_recalculo"}
                and not name.startswith("ajuste_") and (not name.startswith("f") or name in {"fecha_pago", "factor_actualizacion"})]

    @property
    def resumen(self):
        """Identificación ya validada, con las palabras que usa el detalle de la calificación."""
        filas = []
        for campo in [*(c for c in self.identificacion if c.name != "modo"), self["modo"]]:
            valor = self.cleaned_data[campo.name]
            if isinstance(valor, bool):
                valor = "Sí" if valor else "No"
            elif isinstance(campo.field, forms.ChoiceField):
                valor = dict(campo.field.choices)[valor]
            elif isinstance(valor, Decimal):
                valor = format(valor, ".8f")
            filas.append((campo.label, str(valor)))
        return filas

    @property
    def ajustes_ingresados(self):
        return [self[f"ajuste_f{n}"] for n in ACTIVOS if f"ajuste_f{n}" in self.fields
                and self[f"ajuste_f{n}"].value() not in (None, "")]

    @property
    def tiene_ajustes(self):
        return bool(self.ajustes_ingresados)

    @property
    def formulario_ajustes(self):
        if self.modo_ingreso == "MONTOS" and hasattr(self, "resultado"):
            return FactoresFinalesForm(initial={f"f{n}": format(self.resultado.factores[n], ".8f") for n in ACTIVOS})

    @property
    def valores(self):
        return [self[f"f{numero}"] for numero in ACTIVOS]

    def clean(self):
        data = super().clean()
        if self.is_bound and any(self.data.get(prefijo+str(numero)) not in (None, "")
                for numero in PENDIENTES for prefijo in ("f", "ajuste_f")):
            raise ValidationError("F34–F37 están pendientes de definición y no admiten ingreso.")
        data["numero_dividendo"] = data.get("numero_dividendo") or 0
        data["factor_actualizacion"] = data.get("factor_actualizacion") or Decimal(0)
        if self.errors:
            return data
        valores = {numero: data[f"f{numero}"] for numero in ACTIVOS}
        try:
            service = CalculoFactoresService()
            self.resultado = (service.validar(valores, obligatorios=ACTIVOS) if data["modo"] == "FACTORES"
                              else service.calcular(valores, calculables=ACTIVOS, obligatorios=ACTIVOS))
            if data["modo"] == "FACTORES" and data.get("aplicar_ajustes"):
                raise ValidationError("Los ajustes se aplican únicamente a un cálculo por montos.")
            if data.get("confirmar_recalculo"):
                data["aplicar_ajustes"] = False
                for n in ACTIVOS:
                    data.pop(f"ajuste_f{n}", None)
            elif data.get("aplicar_ajustes"):
                calculados = self.resultado
                finales = dict(calculados.factores)
                finales.update({n: data[f"ajuste_f{n}"] for n in ACTIVOS if data.get(f"ajuste_f{n}") is not None})
                validados = service.validar(finales, obligatorios=ACTIVOS)
                self.ajustados = frozenset(n for n in ACTIVOS if finales[n] != calculados.factores[n])
                self.resultado = ResultadoFactores(validados.factores, validados.suma_f8_f19, calculados.base_calculo)
            if self.resultado.base_calculo is not None and self.resultado.base_calculo > Decimal("9999999999999999.99"):
                raise ValidationError("La base total supera los 16 enteros y 2 decimales permitidos.")
        except ErrorFactores as error:
            self.add_error(f"f{error.factor}" if error.factor else None, str(error))
        return data

    def datos_serializables(self):
        # Solo datos ya validados; no se incluyen campos extra del POST.
        return {name: (format(value, "f") if isinstance(value, Decimal) else value if isinstance(value, bool) else str(value))
                for name, value in self.cleaned_data.items()
                if name != "confirmar_recalculo"
                and not (name in {"no_inscrito", "tipo_sociedad", "aplicar_ajustes"} and not value)
                and not (name.startswith("ajuste_") and value is None)}


class FactoresFinalesForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for n, concepto in CATALOGO:
            if n in ACTIVOS:
                self.fields[f"f{n}"] = DecimalEstricto(label=f"F{n} · {concepto}", min_value=0,
                    max_value=1, max_digits=9, decimal_places=8)

    def clean(self):
        data = super().clean()
        if any(self.data.get(f"f{n}") not in (None, "") for n in PENDIENTES):
            raise ValidationError("F34–F37 están pendientes de definición y no admiten ingreso.")
        return data


def con_ajustes(original, ajustes):
    if original.modo_ingreso != "MONTOS" or not ajustes.is_valid():
        raise ValidationError("Revisa los factores finales antes de continuar.")
    datos = original.datos_serializables()
    datos["aplicar_ajustes"] = True
    datos.update({f"ajuste_f{n}": format(ajustes.cleaned_data[f"f{n}"], "f") for n in ACTIVOS})
    form = IngresoManualForm(datos, registro_existente=original.registro_existente)
    if not form.is_valid():
        raise ValidationError("Los factores finales no cumplen rango, precisión o suma F8–F19.")
    return form


class FiltrosForm(forms.Form):
    origen = forms.ChoiceField(label="Origen", choices=(("", "Todos los orígenes"),
        ("SISTEMA", "Bolsa"), ("MANUAL", "Corredor – manual"), ("ARCHIVO", "Corredor – archivo")), required=False)
    mercado = forms.ChoiceField(label="Mercado", choices=(("", "Todos los mercados"), *MERCADOS), required=False)
    ejercicio = EnteroEstricto(label="Ejercicio", digitos=4, exactos=True, min_value=1000, max_value=9999, required=False)
    instrumento = forms.CharField(label="Instrumento", max_length=50, required=False)
