"""Prevalencia de versiones locales dentro del corredor de sesión."""
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404

from calificaciones.models import Calificacion
from cuentas.access import Accion, contexto_de_sesion, corredor_de_sesion

LLAVE = ("ejercicio", "mercado", "instrumento", "fecha_pago", "secuencia")


def vigentes(request):
    contexto_de_sesion(request).exigir(Accion.CONSULTAR)
    corredor = corredor_de_sesion(request)
    locales = Calificacion.objects.filter(corredor_id=corredor, estado="VIGENTE",
        **{campo: OuterRef(campo) for campo in LLAVE})
    return Calificacion.objects.filter(
        Q(corredor_id=corredor, estado="VIGENTE") |
        (Q(origen="SISTEMA", corredor__isnull=True, estado="VIGENTE") & ~Exists(locales)))


def obtener_visible(request, pk):
    return get_object_or_404(vigentes(request), pk=pk)


def llave(item):
    return {campo: getattr(item, campo) for campo in LLAVE}


def vuelve_bolsa(item):
    return Calificacion.objects.filter(origen="SISTEMA", corredor__isnull=True, **llave(item)).exists()
