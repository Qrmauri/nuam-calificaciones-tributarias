from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core import signing
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from calificaciones import changes, services
from calificaciones.diferencias import diferencias_modificacion
from calificaciones.forms import FactoresFinalesForm, IngresoManualForm, con_ajustes
from calificaciones.selectors import obtener_visible
from catalogo.factores import CATALOGO
from catalogo.models import catalogo_vigente
from cuentas.access import Accion, contexto_de_sesion, corredor_de_sesion


@login_required
@require_POST
@never_cache
def ajustar(request, pk=None):
    # Sin pk ajusta la vista previa de un ingreso; con pk, una modificación.
    contexto_de_sesion(request).exigir(Accion.INGRESAR if pk is None else Accion.MODIFICAR)
    corredor_de_sesion(request)
    token = request.POST.get("token")
    item = None
    try:
        if pk is None:
            _, _, original = services.leer_previa(request, token)
        else:
            payload = changes._leer(request, token, "MODIFICAR")
            if payload["objetivo"]["id"] != pk:
                raise ValidationError("El formulario corresponde a otro registro.")
            item = obtener_visible(request, pk)
            original = IngresoManualForm(payload.get("datos"), registro_existente=True)
            if not original.is_valid():
                raise ValidationError("La revisión dejó de cumplir las reglas.")
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("calificaciones:listado")
    ajustes = FactoresFinalesForm(request.POST)
    status = 200
    try:
        nuevo = con_ajustes(original, ajustes)
        if item:
            token = changes.preparar_modificacion(request, token, nuevo)
        else:
            payload = signing.loads(token, salt=services.SALT, max_age=services.VIGENCIA_PREVIA)
            payload["datos"] = nuevo.datos_serializables()
            token = signing.dumps(payload, salt=services.SALT)
        original = nuevo
    except ValidationError as error:
        ajustes.add_error(None, " ".join(error.messages))
        status = 400
    factores = [{"numero": n, "concepto": concepto, "valor": original.resultado.factores.get(n),
        "monto": original.cleaned_data.get(f"f{n}")} for n, concepto in catalogo_vigente()]
    return render(request, "calificaciones/previa_cambio.html" if item else "calificaciones/previa.html",
        {"item": item, "form": original, "token": token, "factores": factores,
         "diferencias": diferencias_modificacion(item, original, [(f["numero"], f["concepto"]) for f in factores]) if item else None,
         "ajustes_form": ajustes if status == 400 else original.formulario_ajustes}, status=status)
