from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def factor8(valor):
    """Presenta ocho decimales, también para el cero Oracle Decimal('0E-8')."""
    if not isinstance(valor, Decimal) and type(valor) is not int:
        return "—"
    return format(valor, ".8f")
