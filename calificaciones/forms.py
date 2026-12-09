"""Formularios del mantenedor. Toda validación se repite aquí y en los servicios."""

from decimal import Decimal, InvalidOperation

from django import forms

from calculo.servicio import ErrorCalculo, calcular_factores, validar_factor, validar_factores
from calificaciones.models import Mercado, MetodoIngreso, Origen, TipoSociedad
from calificaciones.services import Valores, texto_decimal
from catalogo.models import FACTORES_OPCIONALES, NUMEROS_FACTOR, Factor

FORMATOS_FECHA = ["%d-%m-%Y", "%Y-%m-%d"]


def a_decimal(texto):
    """Acepta coma o punto como separador decimal. Sin separador de miles."""
    texto = (texto or "").strip().replace(",", ".")
    if not texto:
        return None
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        raise forms.ValidationError("Debe ser numérico.") from None
    if not valor.is_finite():
        raise forms.ValidationError("Debe ser numérico.")
    return valor


def nombres_factores():
    nombres = dict(Factor.objects.values_list("n_factor", "concepto"))
    return {n: nombres.get(n, f"Factor {n}") for n in NUMEROS_FACTOR}


class BusquedaForm(forms.Form):
    mercado = forms.ChoiceField(choices=[("", "Todos")] + Mercado.choices, required=False)
    origen = forms.ChoiceField(choices=[("", "Todos")] + Origen.choices, required=False)
    ejercicio = forms.IntegerField(label="Período (ejercicio)", min_value=1900, max_value=9999, required=False)


class CalificacionForm(forms.Form):
    """Datos básicos (HU02) + montos (HU03) + factores (HU04) en un solo formulario.

    accion=calcular recalcula los factores desde los montos y vuelve a mostrar el
    formulario; accion=grabar guarda. Al grabar por montos se recalcula en el servidor:
    un factor distinto del calculado se guarda tal cual y se marca como editado
    (HU04 esc. 2), nunca se sobrescribe en silencio.
    """

    ejercicio = forms.IntegerField(min_value=1900, max_value=9999)
    mercado = forms.ChoiceField(choices=Mercado.choices)
    instrumento = forms.CharField(max_length=50)
    fecha_pago = forms.DateField(
        label="Fecha de pago",
        input_formats=FORMATOS_FECHA,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    numero_dividendo = forms.IntegerField(label="Dividendo", min_value=0, max_value=9_999_999_999, initial=0)
    descripcion = forms.CharField(label="Descripción", max_length=200)
    tipo_sociedad = forms.ChoiceField(choices=[("", "—")] + TipoSociedad.choices, required=False)
    valor_historico = forms.IntegerField(label="Valor histórico", min_value=0, max_value=9_999_999_999)
    acogido_isfut = forms.BooleanField(label="Acogido a ISFUT", required=False)
    no_inscrito = forms.BooleanField(label="Instrumento no inscrito", required=False)
    factor_actualizacion = forms.CharField(label="Factor de actualización", initial="0", required=False)
    metodo = forms.ChoiceField(choices=MetodoIngreso.choices, initial=MetodoIngreso.FACTORES, widget=forms.RadioSelect)
    version = forms.IntegerField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args, llave_fija=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.pide_confirmacion = False
        self.nombres = nombres_factores()
        for n in NUMEROS_FACTOR:
            nombre = self.nombres[n]
            self.fields[f"monto_{n}"] = forms.CharField(label=f"M{n}", required=False, help_text=nombre)
            self.fields[f"factor_{n}"] = forms.CharField(
                label=f"F{n}", required=False, help_text=nombre
            )
        if llave_fija:
            # La llave de HU09 no se modifica; se muestra pero no se acepta del POST.
            for nombre in ("ejercicio", "mercado", "instrumento", "fecha_pago"):
                self.fields[nombre].disabled = True

    CAMPOS_BASICOS = (
        "ejercicio", "mercado", "instrumento", "fecha_pago", "numero_dividendo", "descripcion",
        "tipo_sociedad", "valor_historico", "factor_actualizacion", "acogido_isfut", "no_inscrito",
    )

    def campos_basicos(self):
        return [self[nombre] for nombre in self.CAMPOS_BASICOS]

    def filas_factores(self):
        for n in NUMEROS_FACTOR:
            yield {
                "n": n,
                "nombre": self.nombres[n],
                "monto": self[f"monto_{n}"],
                "factor": self[f"factor_{n}"],
                "opcional": n in FACTORES_OPCIONALES,
            }

    def clean_factor_actualizacion(self):
        return a_decimal(self.cleaned_data.get("factor_actualizacion")) or Decimal(0)

    def clean(self):
        datos = super().clean()
        montos, factores = {}, {}
        for n in NUMEROS_FACTOR:
            for prefijo, destino in (("monto", montos), ("factor", factores)):
                campo = f"{prefijo}_{n}"
                try:
                    destino[n] = a_decimal(datos.get(campo))
                except forms.ValidationError as error:
                    self.add_error(campo, error)
            if factores.get(n) is not None:
                motivo = validar_factor(factores[n])
                if motivo:
                    self.add_error(f"factor_{n}", motivo)
        self.montos, self.factores = montos, factores
        return datos

    def calcular(self):
        """Devuelve un formulario nuevo con los factores calculados, o agrega el error."""
        montos = {n: v for n, v in self.montos.items() if v is not None}
        if not montos:
            self.add_error(None, "Ingrese al menos un monto para calcular.")
            return None
        try:
            base, factores = calcular_factores(montos)
        except ErrorCalculo as error:
            self.add_error(None, str(error))
            return None
        # HU05 esc. 3: advertir antes de reemplazar factores que difieren del cálculo.
        reemplazados = [
            n for n in NUMEROS_FACTOR
            if self.factores.get(n) is not None and self.factores.get(n) != factores.get(n)
        ]
        if reemplazados and not self.data.get("confirmar_recalculo"):
            lista = ", ".join(f"F{n}" for n in reemplazados)
            self.add_error(
                None,
                f"Recalcular reemplazará factores editados ({lista}). "
                "Marque «Confirmar reemplazo» y presione «Calcular» otra vez.",
            )
            self.pide_confirmacion = True
            return None
        datos = self.data.copy()
        datos.pop("confirmar_recalculo", None)
        datos["metodo"] = MetodoIngreso.MONTOS
        for n, valor in factores.items():
            texto = "" if valor is None else texto_decimal(valor)
            datos[f"factor_{n}"] = texto
        self.base = base
        return datos

    def valores(self):
        """Valores finales para el servicio, o None si hay errores (agregados al form)."""
        metodo = self.cleaned_data["metodo"]
        base = None
        montos = {}
        editados = set()
        if metodo == MetodoIngreso.MONTOS:
            montos = {n: v for n, v in self.montos.items() if v is not None}
            try:
                base, calculados = calcular_factores(montos)
            except ErrorCalculo as error:
                self.add_error(None, f"{error} Presione «Calcular» con montos válidos.")
                return None
            editados = {
                n for n in NUMEROS_FACTOR if calculados.get(n) != self.factores.get(n)
            }
        errores = validar_factores(self.factores)
        for clave, motivo in errores.items():
            self.add_error(None if clave == "suma" else f"factor_{clave}", motivo)
        if errores:
            return None
        return Valores(factores=self.factores, metodo=metodo, montos=montos, base=base, editados=frozenset(editados))

    def datos_basicos(self):
        return {nombre: self.cleaned_data[nombre] for nombre in self.CAMPOS_BASICOS}


def iniciales_desde(calificacion):
    iniciales = {
        nombre: getattr(calificacion, nombre)
        for nombre in (
            "ejercicio", "mercado", "instrumento", "fecha_pago", "numero_dividendo", "descripcion",
            "tipo_sociedad", "valor_historico", "acogido_isfut", "no_inscrito",
        )
    }
    iniciales["factor_actualizacion"] = texto_decimal(calificacion.factor_actualizacion)
    iniciales["metodo"] = calificacion.metodo_ingreso
    iniciales["version"] = calificacion.version
    for valor in calificacion.valores.all():
        if valor.valor is not None:
            iniciales[f"factor_{valor.factor_id}"] = texto_decimal(valor.valor)
        if valor.monto is not None:
            iniciales[f"monto_{valor.factor_id}"] = texto_decimal(valor.monto)
    return iniciales
