def administracion(request):
    contexto = getattr(request, "contexto_acceso", None)
    return {"admin_contexto": contexto is not None and contexto.rol == "ADMIN",
            "corredor_admin": getattr(request, "corredor_contexto", None)}
