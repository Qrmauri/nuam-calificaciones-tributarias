from django import forms

from cargas.csv_format import MAX_BYTES


class SubirCsvForm(forms.Form):
    tipo = forms.ChoiceField(label="Contenido del archivo", choices=(("FACTORES", "Factores directos"), ("MONTOS", "Montos")))
    archivo = forms.FileField(label="Archivo CSV", widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
                              help_text="UTF-8, hasta 1 MiB y 500 filas de datos. Descarga la plantilla del formato elegido.")

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if archivo.size > MAX_BYTES:
            raise forms.ValidationError("El archivo no debe superar 1 MiB.")
        if not archivo.name.lower().endswith(".csv"):
            raise forms.ValidationError("Selecciona un archivo con extensión .csv.")
        return archivo
