from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import render

from auditoria.models import Operacion
from auditoria.services import log_visible_para
from cuentas.models import Corredor, Permiso


class FiltroLogForm(forms.Form):
    desde = forms.DateField(required=False, input_formats=["%Y-%m-%d", "%d-%m-%Y"],
                            widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, input_formats=["%Y-%m-%d", "%d-%m-%Y"],
                            widget=forms.DateInput(attrs={"type": "date"}))
    usuario = forms.CharField(required=False, max_length=150)
    instrumento = forms.CharField(required=False, max_length=50)
    operacion = forms.ChoiceField(label="Operación", choices=[("", "Todas")] + Operacion.choices, required=False)
    corredor = forms.ModelChoiceField(queryset=Corredor.objects.all(), required=False, empty_label="Todos")


@login_required
def log(request):
    """HU11 esc. 2: filtros por fecha, usuario, instrumento y operación; ADMIN filtra corredor."""
    if not request.user.tiene_permiso(Permiso.VER_LOG):
        raise PermissionDenied
    global_ = request.user.tiene_permiso(Permiso.VER_LOG_GLOBAL)
    form = FiltroLogForm(request.GET or None)
    if not global_:
        del form.fields["corredor"]
    registros = log_visible_para(request.user).select_related("usuario", "corredor", "calificacion")
    if form.is_valid():
        datos = form.cleaned_data
        if datos.get("desde"):
            registros = registros.filter(fecha_hora__date__gte=datos["desde"])
        if datos.get("hasta"):
            registros = registros.filter(fecha_hora__date__lte=datos["hasta"])
        if datos.get("usuario"):
            registros = registros.filter(usuario__username__icontains=datos["usuario"])
        if datos.get("instrumento"):
            registros = registros.filter(calificacion__instrumento__icontains=datos["instrumento"])
        if datos.get("operacion"):
            registros = registros.filter(operacion=datos["operacion"])
        if global_ and datos.get("corredor"):
            registros = registros.filter(corredor=datos["corredor"])
    pagina = Paginator(registros, 50).get_page(request.GET.get("pagina"))
    parametros = request.GET.copy()
    parametros.pop("pagina", None)
    return render(
        request,
        "auditoria/log.html",
        {"form": form, "pagina": pagina, "global": global_, "parametros": parametros.urlencode()},
    )
