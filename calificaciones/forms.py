from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from calculo.services import CalculoFactoresService
from calculo.validation import ErrorFactores, decimal_no_negativo
from catalogo.factores import ACTIVOS, CATALOGO, MERCADOS, PENDIENTES


class DecimalEstricto(forms.DecimalField):
    """Rechaza float, exponentes y separadores ambiguos antes del parser Django."""
    def to_python(self, value):
        if value not in self.empty_values:
            try:
                value = decimal_no_negativo(value, None)
            except ErrorFactores as error:
                raise ValidationError(str(error), code=error.codigo) from error
        return super().to_python(value)


class IngresoManualForm(forms.Form):
    modo = forms.ChoiceField(label="Forma de ingreso", choices=(("MONTOS", "Montos"), ("FACTORES", "Factores directos")))
    mercado = forms.ChoiceField(label="Mercado", choices=MERCADOS)
    ejercicio = forms.IntegerField(label="Ejercicio", min_value=1000, max_value=9999)
    instrumento = forms.CharField(label="Instrumento", max_length=50)
    fecha_pago = forms.DateField(label="Fecha de pago", input_formats=["%Y-%m-%d"], widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    valor_historico = forms.IntegerField(label="Valor histórico", min_value=0, max_value=9999999999)
    descripcion = forms.CharField(label="Descripción", max_length=200)
    numero_dividendo = forms.IntegerField(label="Número de dividendo", min_value=0, max_value=9999999999, initial=0, required=False)
    factor_actualizacion = DecimalEstricto(label="Factor de actualización", min_value=0, max_digits=18, decimal_places=8, initial=Decimal(0), required=False)
    acogido_isfut = forms.BooleanField(label="Acogido a ISFUT", required=False)
    no_inscrito = forms.BooleanField(label="Instrumento no inscrito", required=False)
    tipo_sociedad = forms.ChoiceField(label="Tipo de sociedad", choices=(("", "Sin especificar"), ("A", "A"), ("C", "C")), required=False)

    def __init__(self, data=None, *args, modo="MONTOS", **kwargs):
        super().__init__(data, *args, **kwargs)
        self.modo_ingreso = data.get("modo", modo) if data is not None else modo
        self.initial.setdefault("modo", self.modo_ingreso)
        for numero, concepto in CATALOGO:
            if numero in ACTIVOS:
                self.fields[f"f{numero}"] = DecimalEstricto(
                    label=f"F{numero} · {concepto}", min_value=0,
                    max_value=Decimal(1) if self.modo_ingreso == "FACTORES" else None,
                    max_digits=9 if self.modo_ingreso == "FACTORES" else 18,
                    decimal_places=8 if self.modo_ingreso == "FACTORES" else 2,
                    widget=forms.NumberInput(attrs={"step": "0.00000001" if self.modo_ingreso == "FACTORES" else "0.01", "inputmode": "decimal"}),
                )
        for name, field in self.fields.items():
            if name != "acogido_isfut":
                field.widget.attrs["aria-describedby"] = f"{self[name].auto_id}_error"

    @property
    def identificacion(self):
        return [self[name] for name in self.fields if not name.startswith("f") or name in {"fecha_pago", "factor_actualizacion"}]

    @property
    def valores(self):
        return [self[f"f{numero}"] for numero in ACTIVOS]

    def clean(self):
        data = super().clean()
        if self.is_bound and any(self.data.get(f"f{numero}") not in (None, "") for numero in PENDIENTES):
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
            if self.resultado.base_calculo is not None and self.resultado.base_calculo > Decimal("9999999999999999.99"):
                raise ValidationError("La base total supera los 16 enteros y 2 decimales permitidos.")
        except ErrorFactores as error:
            self.add_error(f"f{error.factor}" if error.factor else None, str(error))
        return data

    def datos_serializables(self):
        # Solo datos ya validados; no se incluyen campos extra del POST.
        return {name: (format(value, "f") if isinstance(value, Decimal) else value if isinstance(value, bool) else str(value))
                for name, value in self.cleaned_data.items()
                if not (name in {"no_inscrito", "tipo_sociedad"} and not value)}


class FiltrosForm(forms.Form):
    origen = forms.ChoiceField(label="Origen", choices=(("", "Todos los orígenes"),
        ("SISTEMA", "Bolsa"), ("MANUAL", "Corredor – manual"), ("ARCHIVO", "Corredor – archivo")), required=False)
    mercado = forms.ChoiceField(label="Mercado", choices=(("", "Todos los mercados"), *MERCADOS), required=False)
    ejercicio = forms.IntegerField(label="Ejercicio", min_value=1000, max_value=9999, required=False)
    instrumento = forms.CharField(label="Instrumento", max_length=50, required=False)
