from django import forms

from auditoria.models import LogOperacion
from cuentas.models import Corredor


class FiltrosAuditoriaForm(forms.Form):
    desde = forms.DateField(label="Desde", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    usuario = forms.CharField(label="Usuario", required=False, max_length=150)
    instrumento = forms.CharField(label="Instrumento", required=False, max_length=50)
    operacion = forms.ChoiceField(label="Operación", required=False, choices=(("", "Todas"), *LogOperacion.Operacion.choices))
    corredor = forms.ModelChoiceField(label="Filtrar auditoría por corredor", required=False,
        queryset=Corredor.objects.all(), empty_label="Todos, incluidos eventos globales")

    def __init__(self, *args, global_=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not global_:
            self.fields.pop("corredor")

    def clean(self):
        data = super().clean()
        if data.get("desde") and data.get("hasta") and data["desde"] > data["hasta"]:
            raise forms.ValidationError("La fecha inicial no puede superar la final.")
        return data
