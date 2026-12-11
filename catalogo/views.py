from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from auditoria.services import AuditoriaService
from catalogo.models import Factor
from cuentas import admin_services
from cuentas.access import Accion, contexto_de_sesion


class ConceptoForm(forms.Form):
    concepto = forms.CharField(label="Concepto provisional", max_length=200)
    token = forms.CharField(widget=forms.HiddenInput)


def snapshot(item):
    return {"numero": item.numero, "concepto": item.concepto, "version": item.version}


@login_required
@require_GET
@never_cache
def listado(request):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_CATALOGO)
    return render(request, "catalogo/listado.html", {"factores": Factor.objects.all()})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
def editar(request, pk):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_CATALOGO)
    item = get_object_or_404(Factor, pk=pk)
    form = ConceptoForm(request.POST if request.method == "POST" else None, initial={
        "concepto": item.concepto, "token": admin_services.token_formulario(request, "factor_editar", item)})
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            payload = admin_services._leer_token(request, form.cleaned_data["token"], "factor_editar", item.pk)
            with transaction.atomic(using="default", durable=True):
                contexto = admin_services._administrador_bloqueado(request, Accion.GESTIONAR_CATALOGO)
                locked = Factor.objects.select_for_update().get(pk=item.pk)
                admin_services._verificar_version(payload, locked)
                antes = snapshot(locked)
                if locked.concepto != form.cleaned_data["concepto"]:
                    locked.concepto, locked.version = form.cleaned_data["concepto"], locked.version+1
                    locked.full_clean()
                    locked.save(update_fields=["concepto", "version"])
                    AuditoriaService.registrar_administrativa(usuario_id=contexto.usuario_id,
                        entidad="CATALOGO", objetivo_id=item.pk, operacion="ACTUALIZA_CATALOGO",
                        antes=antes, despues=snapshot(locked))
        except (ValidationError, DatabaseError) as error:
            status = 200 if isinstance(error, ValidationError) else 503
            form.add_error(None, " ".join(error.messages) if isinstance(error, ValidationError)
                           else "Oracle no pudo confirmar el concepto y su auditoría.")
        else:
            messages.success(request, "Concepto guardado con su auditoría. Las reglas de cálculo no cambian.")
            return redirect("catalogo:listado")
    return render(request, "cuentas/admin_form.html", {"form": form, "titulo": f"Editar concepto F{item.pk}",
        "ayuda": "Solo se modifica el nombre provisional. F34–F37 siguen bloqueados y la homologación requiere validación de nuam.",
        "boton": "Guardar concepto"}, status=status)
