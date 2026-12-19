"""Gestión de cuentas y corredores; cambios y log en una sola transacción Oracle."""
from uuid import uuid4

from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.views.decorators.debug import sensitive_variables

from auditoria.services import AuditoriaService
from cuentas.access import CORREDOR_SESSION_KEY, Accion, contexto_de_sesion
from cuentas.models import Corredor, Usuario

SALT = "cuentas.administracion.v1"
ACCIONES = {"usuario_nuevo": Accion.GESTIONAR_USUARIOS, "usuario_editar": Accion.GESTIONAR_USUARIOS,
            "usuario_clave": Accion.GESTIONAR_USUARIOS, "corredor_nuevo": Accion.GESTIONAR_CORREDORES,
            "corredor_editar": Accion.GESTIONAR_CORREDORES, "seleccionar": Accion.SELECCIONAR_CORREDOR,
            "factor_editar": Accion.GESTIONAR_CATALOGO}


def _version(objeto):
    return objeto.version_acceso if isinstance(objeto, Usuario) else objeto.version if objeto else None


def token_formulario(request, accion, objetivo=None):
    contexto = contexto_de_sesion(request)
    contexto.exigir(ACCIONES[accion])
    return signing.dumps({"actor": contexto.usuario_id, "acceso": request.user.version_acceso,
        "accion": accion, "ambito": contexto.corredor_id if accion != "seleccionar" else None,
        "objetivo": objetivo.pk if objetivo else None, "version": _version(objetivo), "nonce": str(uuid4())}, salt=SALT)


def _leer_token(request, token, accion, objetivo_id=None):
    contexto = contexto_de_sesion(request)
    contexto.exigir(ACCIONES[accion])
    try:
        if not isinstance(token, str) or len(token) > 4096:
            raise ValueError
        payload = signing.loads(token, salt=SALT, max_age=1800)
        if (payload["actor"] != contexto.usuario_id or payload["acceso"] != request.user.version_acceso
                or payload["accion"] != accion or payload["objetivo"] != objetivo_id
                or (accion != "seleccionar" and payload["ambito"] != contexto.corredor_id)):
            raise ValueError
    except (signing.BadSignature, KeyError, TypeError, ValueError) as error:
        raise ValidationError("El formulario venció o cambió el contexto. Vuelve a abrirlo antes de guardar.") from error
    return payload


def _administrador_bloqueado(request, permiso):
    contexto = contexto_de_sesion(request)
    contexto.exigir(permiso)
    # Orden estable: evita carreras entre administradores que cambian permisos mutuos.
    list(Usuario.objects.using("default").select_for_update().filter(rol="ADMIN", is_active=True).order_by("pk"))
    actor = get_object_or_404(Usuario.objects.using("default").select_for_update(), pk=contexto.usuario_id)
    if not actor.is_active or actor.rol != "ADMIN" or actor.version_acceso != request.user.version_acceso:
        raise PermissionDenied("Los permisos de tu cuenta cambiaron. Inicia sesión nuevamente.")
    return contexto


def snapshot_usuario(user):
    return {"id": user.pk, "usuario": user.username, "rol": user.rol, "corredor_id": user.corredor_id,
            "nombre": user.first_name, "correo": user.email, "otp_habilitado": user.otp_habilitado,
            "corredor_nombre": user.corredor.nombre if user.corredor_id else None,
            "activo": user.is_active, "version": user.version_acceso}


def snapshot_corredor(corredor):
    return {"id": corredor.pk, "nombre": corredor.nombre, "version": corredor.version}


def _verificar_version(payload, objeto):
    if payload["version"] != _version(objeto):
        raise ValidationError("El registro cambió después de abrir el formulario. Revisa sus datos nuevamente.")


def _corredor_usuario(contexto, rol, actual=None, asignar=False):
    if rol == "ADMIN":
        return None
    if actual and actual.rol != "ADMIN" and not asignar:
        return actual.corredor_id
    if contexto.corredor_id is None:
        raise ValidationError("Selecciona un corredor activo para asignar un usuario OPERADOR o REVISION.")
    return get_object_or_404(Corredor.objects.using("default"), pk=contexto.corredor_id).pk


def _datos_verificacion(user, datos):
    user.first_name = datos.get("first_name", user.first_name)
    user.email = datos.get("email", user.email).strip()
    user.otp_habilitado = datos.get("otp_habilitado", user.otp_habilitado)
    if user.requiere_otp and not user.email:
        raise ValidationError("Indica el correo que recibirá el código de verificación.")


@sensitive_variables()
def crear_usuario(request, datos, token):
    _leer_token(request, token, "usuario_nuevo")
    with transaction.atomic(using="default", durable=True):
        contexto = _administrador_bloqueado(request, Accion.GESTIONAR_USUARIOS)
        user = Usuario(username=datos["username"], rol=datos["rol"], is_active=datos["is_active"],
                       corredor_id=_corredor_usuario(contexto, datos["rol"]))
        _datos_verificacion(user, datos)
        if datos["password1"] != datos["password2"]:
            raise ValidationError("Las contraseñas no coinciden.")
        user.clean()
        validate_password(datos["password1"], user=user)
        user.set_password(datos["password1"])
        user.full_clean()
        user.save(using="default", force_insert=True)
        AuditoriaService.registrar_administrativa(usuario_id=contexto.usuario_id, entidad="USUARIO", objetivo_id=user.pk,
            operacion="ALTA_USUARIO", antes={}, despues=snapshot_usuario(user))
        return user


def editar_usuario(request, usuario_id, datos, token):
    payload = _leer_token(request, token, "usuario_editar", usuario_id)
    with transaction.atomic(using="default", durable=True):
        contexto = _administrador_bloqueado(request, Accion.GESTIONAR_USUARIOS)
        user = get_object_or_404(Usuario.objects.using("default").select_for_update(), pk=usuario_id)
        _verificar_version(payload, user)
        if user.pk == contexto.usuario_id and (datos["rol"] != "ADMIN" or not datos["is_active"]):
            raise ValidationError("No puedes desactivarte ni retirar tu propio rol ADMIN.")
        antes = snapshot_usuario(user)
        corredor_id = _corredor_usuario(contexto, datos["rol"], user, datos.get("asignar_corredor", False))
        user.username, user.rol, user.is_active, user.corredor_id = datos["username"], datos["rol"], datos["is_active"], corredor_id
        _datos_verificacion(user, datos)
        user.full_clean()
        if snapshot_usuario(user) == antes:
            return user, False
        user.version_acceso += 1
        user.full_clean()
        user.save(using="default", update_fields=["username", "rol", "is_active", "corredor", "version_acceso",
                                                   "first_name", "email", "otp_habilitado"])
        AuditoriaService.registrar_administrativa(usuario_id=contexto.usuario_id, entidad="USUARIO", objetivo_id=user.pk,
            operacion="ACTUALIZA_USUARIO", antes=antes, despues=snapshot_usuario(user))
        return user, True


@sensitive_variables()
def restablecer_clave(request, usuario_id, password1, password2, token):
    payload = _leer_token(request, token, "usuario_clave", usuario_id)
    with transaction.atomic(using="default", durable=True):
        contexto = _administrador_bloqueado(request, Accion.GESTIONAR_USUARIOS)
        user = get_object_or_404(Usuario.objects.using("default").select_for_update(), pk=usuario_id)
        _verificar_version(payload, user)
        if password1 != password2:
            raise ValidationError("Las contraseñas no coinciden.")
        validate_password(password1, user=user)
        antes = snapshot_usuario(user)
        user.set_password(password1)
        user.intentos_fallidos, user.bloqueado_hasta = 0, None
        user.version_acceso += 1
        user.full_clean()
        user.save(using="default", update_fields=["password", "version_acceso", "intentos_fallidos", "bloqueado_hasta"])
        AuditoriaService.registrar_administrativa(usuario_id=contexto.usuario_id, entidad="USUARIO", objetivo_id=user.pk,
            operacion="CLAVE_USUARIO", antes=antes, despues={**snapshot_usuario(user), "credencial": "restablecida"})
        return user


def guardar_corredor(request, nombre, token, corredor_id=None):
    accion = "corredor_editar" if corredor_id else "corredor_nuevo"
    payload = _leer_token(request, token, accion, corredor_id)
    with transaction.atomic(using="default", durable=True):
        contexto = _administrador_bloqueado(request, Accion.GESTIONAR_CORREDORES)
        corredor = get_object_or_404(Corredor.objects.using("default").select_for_update(), pk=corredor_id) if corredor_id else Corredor()
        if corredor_id:
            _verificar_version(payload, corredor)
        antes = snapshot_corredor(corredor) if corredor_id else {}
        corredor.nombre = nombre.strip()
        if antes and corredor.nombre == antes["nombre"]:
            return corredor, False
        if corredor_id:
            corredor.version += 1
        corredor.full_clean()
        corredor.save(using="default")
        AuditoriaService.registrar_administrativa(usuario_id=contexto.usuario_id, entidad="CORREDOR", objetivo_id=corredor.pk,
            operacion="ACTUALIZA_CORREDOR" if antes else "ALTA_CORREDOR", antes=antes, despues=snapshot_corredor(corredor))
        return corredor, True


def seleccionar_corredor(request, corredor_id, token):
    _leer_token(request, token, "seleccionar")
    anterior = request.session[CORREDOR_SESSION_KEY]
    modified_before = request.session.modified
    try:
        with transaction.atomic(using="default", durable=True):
            contexto = _administrador_bloqueado(request, Accion.SELECCIONAR_CORREDOR)
            corredor = get_object_or_404(Corredor.objects.using("default"), pk=corredor_id) if corredor_id is not None else None
            destino = corredor.pk if corredor else None
            if anterior == destino:
                return corredor, False
            previo = Corredor.objects.using("default").filter(pk=anterior).first() if anterior else None
            request.session[CORREDOR_SESSION_KEY] = destino
            # Las sesiones usan el ORM Oracle: persistir dentro de la misma transacción que el log.
            request.session.save()
            AuditoriaService.registrar_administrativa(usuario_id=contexto.usuario_id, entidad="CONTEXTO", objetivo_id=contexto.usuario_id,
                operacion="CONTEXTO_ADMIN", antes={"corredor_id": anterior, "corredor_nombre": previo.nombre if previo else None},
                despues={"corredor_id": destino, "corredor_nombre": corredor.nombre if corredor else None})
            return corredor, True
    except Exception:
        request.session[CORREDOR_SESSION_KEY] = anterior
        request.session.modified = modified_before
        raise
