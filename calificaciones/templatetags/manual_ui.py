"""Widgets de presentación; no modifica el formulario ni sus validadores."""
import re

from django import forms, template

register = template.Library()


@register.filter
def manual_input(field):
    attrs = dict(field.field.widget.attrs)
    descriptions = [f"{field.auto_id}_error", f"{field.auto_id}_client_error"]
    if field.name in {"numero_dividendo", "factor_actualizacion", "ejercicio"}:
        descriptions.append(f"{field.auto_id}_help")
    attrs.update({"aria-describedby": " ".join(descriptions),
                  "aria-invalid": "true" if field.errors else "false"})
    if re.fullmatch(r"f(?:[89]|[12][0-9]|3[0-3])", field.name):
        attrs.update({"inputmode": "decimal", "autocomplete": "off", "class": "manual-decimal"})
        attrs.pop("step", None)
        return field.as_widget(widget=forms.TextInput(attrs=attrs))
    if field.name == "ejercicio":
        attrs.update({"inputmode": "numeric", "pattern": "[0-9]{4}", "maxlength": "4"})
        return field.as_widget(widget=forms.TextInput(attrs=attrs))
    return field.as_widget(attrs=attrs)
