from django.http import JsonResponse
from config.release import VERSION
from django.views.decorators.http import require_safe


@require_safe
def live(request):
    """Confirma que Django responde; no certifica disponibilidad de las bases."""
    response = JsonResponse({"status": "ok", "phase": 5, "version": VERSION})
    response["Cache-Control"] = "no-store"
    return response
