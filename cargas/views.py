from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from cargas import csv_factores, services
from calificaciones import services as calificaciones
from cuentas.models import Permiso


class SubirArchivoForm(forms.Form):
    archivo = forms.FileField(label="Archivo CSV")

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if not archivo.name.lower().endswith(".csv"):
            raise forms.ValidationError("Seleccione un archivo .csv.")
        if archivo.size > csv_factores.MAX_BYTES:
            raise forms.ValidationError("El archivo supera 2 MB.")
        return archivo


@login_required
@require_http_methods(["GET", "POST"])
def subir(request):
    calificaciones.exigir(request.user, Permiso.CARGAR)
    form = SubirArchivoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            carga, repetida = services.previsualizar(request.user, form.cleaned_data["archivo"])
        except csv_factores.ArchivoInvalido as error:
            form.add_error("archivo", str(error))
        except services.InformeNoDisponible as error:
            form.add_error(None, str(error))
        else:
            if repetida:
                messages.warning(request, "Este mismo archivo ya se confirmó antes. Se procesará por llave, sin duplicar.")
            return redirect("cargas:previsualizacion", pk=carga.pk)
    return render(
        request,
        "cargas/subir.html",
        {"form": form, "esquema": csv_factores.ESQUEMA, "separador": csv_factores.SEPARADOR},
    )


@login_required
def plantilla(request):
    calificaciones.exigir(request.user, Permiso.CARGAR)
    respuesta = HttpResponse(csv_factores.plantilla(), content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = 'attachment; filename="plantilla_factores.csv"'
    return respuesta


@login_required
def previsualizacion(request, pk):
    carga = services.obtener(request.user, pk)
    try:
        documento = services.informe(request.user, carga)
    except services.InformeNoDisponible as error:
        messages.error(request, str(error))
        return redirect("cargas:subir")
    resultados = {r["fila"]: r["resultado"] for r in documento.get("resultados", [])}
    filas = documento["filas"][:1000]
    for fila in filas:
        fila["etiqueta"] = resultados.get(fila["fila"]) or fila.get("accion") or "—"
    return render(
        request,
        "cargas/previsualizacion.html",
        {"carga": carga, "filas": filas, "total_filas": len(documento["filas"])},
    )


@login_required
@require_POST
def confirmar(request, pk):
    try:
        carga = services.confirmar(request.user, pk)
    except services.InformeNoDisponible as error:
        messages.error(request, str(error))
        return redirect("cargas:previsualizacion", pk=pk)
    messages.success(
        request,
        f"Carga procesada: {carga.leidas} leídas, {carga.creadas} creadas, {carga.actualizadas} actualizadas, "
        f"{carga.rechazadas} rechazadas, {carga.fallidas} fallidas.",
    )
    return redirect("cargas:previsualizacion", pk=pk)


@login_required
@require_POST
def cancelar(request, pk):
    services.cancelar(request.user, pk)
    messages.info(request, "Carga cancelada. No se modificó ninguna calificación.")
    return redirect("cargas:subir")


@login_required
def rechazos(request, pk):
    carga = services.obtener(request.user, pk)
    try:
        documento = services.informe(request.user, carga)
    except services.InformeNoDisponible as error:
        messages.error(request, str(error))
        return redirect("cargas:subir")
    respuesta = HttpResponse(services.reporte_rechazos(documento), content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = f'attachment; filename="rechazos_carga_{carga.pk}.csv"'
    return respuesta
