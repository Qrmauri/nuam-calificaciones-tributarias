"""Widgets de presentación; no modifica el formulario ni sus validadores."""
import re

from django import forms, template

register = template.Library()


@register.filter
def manual_input(field):
    attrs = dict(field.field.widget.attrs)
    descriptions = [f"{field.auto_id}_error", f"{field.auto_id}_client_error"]
    if field.name in {"numero_dividendo", "factor_actualizacion"} or (field.name == "ejercicio" and not field.field.disabled):
        descriptions.append(f"{field.auto_id}_help")
    attrs.update({"aria-describedby": " ".join(descriptions),
                  "aria-invalid": "true" if field.errors else "false"})
    if re.fullmatch(r"f(?:[89]|[12][0-9]|3[0-3])", field.name) or field.name == "factor_actualizacion":
        # Texto con teclado decimal: acepta coma o punto al escribir y el script normaliza a punto.
        attrs.update({"inputmode": "decimal", "autocomplete": "off", "class": "manual-decimal"})
        for clave in ("step", "min", "max"):
            attrs.pop(clave, None)
        return field.as_widget(widget=forms.TextInput(attrs=attrs))
    return field.as_widget(attrs=attrs)
