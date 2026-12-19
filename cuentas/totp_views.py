import base64
from io import BytesIO

import pyotp
import qrcode
import qrcode.image.svg
from cryptography.fernet import InvalidToken
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.http import HttpResponseRedirect, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from cuentas.access import CORREDOR_SESSION_KEY
from cuentas.views import IngresoView, verificar_otp as correo_original, reenviar_otp as reenviar_original
from cuentas import totp as s
from cuentas.models import AutenticadorTOTP


class IngresoTOTP(IngresoView):
    @sensitive_variables()
    def form_valid(self, form):
        user = form.get_user()
        try:
            if not s.habilitado(user):
                return super().form_valid(form)
            destino = self.get_success_url()
            self.request.session.flush()
            self.request.session[s.PENDIENTE] = s.iniciar(user)
            self.request.session['totp_destino'] = destino
            return redirect('cuentas:verificar-autenticador')
        except (DatabaseError, InvalidToken, OSError, ValueError):
            form.add_error(None, 'No pudimos completar la verificación. Vuelve a intentarlo.')
            return self.form_invalid(form)


@never_cache
@require_http_methods(['GET', 'POST'])
@sensitive_post_parameters('codigo')
@sensitive_variables()
def verificar(request):
    if request.user.is_authenticated:
        return redirect('cuentas:cuenta')
    datos = request.session.get(s.PENDIENTE)
    if not datos or timezone.now().timestamp() >= datos.get('hasta', 0):
        request.session.flush()
        return redirect('cuentas:ingresar')
    error = None
    if request.method == 'POST':
        try:
            user = s.verificar(datos, request.POST.get('codigo', ''))
        except (DatabaseError, InvalidToken, OSError, ValueError):
            user = None
        if user:
            destino = request.session.get('totp_destino', reverse('cuentas:cuenta'))
            request.session.flush()
            login(request, user, backend='cuentas.bloqueo.BackendConBloqueo')
            request.session[CORREDOR_SESSION_KEY] = user.corredor_id
            request.session[s.VERIFICADO] = user.get_session_auth_hash()
            if not url_has_allowed_host_and_scheme(destino, {request.get_host()}, require_https=request.is_secure()) or destino.startswith('/cuenta/autenticador/'):
                destino = reverse('cuentas:cuenta')
            return HttpResponseRedirect(destino)
        error = s.ERROR
    return render(request, 'cuentas/totp_verificar.html', {'error': error})


@never_cache
@require_http_methods(['GET', 'POST'])
def correo(request):
    return _correo(request, correo_original)


@never_cache
@require_POST
def reenviar(request):
    return _correo(request, reenviar_original)


def _correo(request, vista):
    from cuentas.otp import PENDIENTE
    datos = request.session.get(PENDIENTE, {})
    if datos.get('usuario') is not None and AutenticadorTOTP.objects.filter(usuario_id=datos.get('usuario'), activo=True).exists():
        request.session.flush()
        return redirect('cuentas:ingresar')
    return vista(request)


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
@sensitive_post_parameters('password', 'codigo')
@sensitive_variables()
def configurar(request):
    error = None
    try:
        record = AutenticadorTOTP.objects.filter(usuario=request.user).first()
        if request.method == 'POST':
            accion = request.POST.get('accion')
            user = None
            if accion == 'preparar':
                if not s.preparar(request.user, request.POST.get('password', '')):
                    error = 'No pudimos preparar el autenticador. Revisa tu contraseña o espera quince minutos si agotaste los intentos.'
                else:
                    prepared = AutenticadorTOTP.objects.get(usuario=request.user)
                    request.session['totp_alta'] = prepared.pendiente_hasta.isoformat()
            elif accion == 'activar' and record and record.pendiente_hasta and request.session.get('totp_alta') == record.pendiente_hasta.isoformat():
                user = s.activar(request.user, request.POST.get('codigo', ''))
                if not user:
                    error = s.ERROR
            elif accion == 'desactivar' and record and record.activo:
                user = s.desactivar(request.user, request.POST.get('password', ''), request.POST.get('codigo', ''))
                if not user:
                    error = s.ERROR
            if user:
                request.session.pop('totp_alta', None)
                update_session_auth_hash(request, user)
                request.user = user
                request.session[s.VERIFICADO] = user.get_session_auth_hash()
                messages.success(request, 'Configuración guardada. Las otras sesiones anteriores quedaron cerradas.')
                return redirect('cuentas:configurar-autenticador')
            record = AutenticadorTOTP.objects.filter(usuario=request.user).first()
        qr = secreto = None
        if record and not record.activo and record.pendiente_hasta and timezone.now() < record.pendiente_hasta and record.pendiente_firma == request.user.get_session_auth_hash() and request.session.get('totp_alta') == record.pendiente_hasta.isoformat():
            secreto = s.cifrador().decrypt(record.pendiente_cifrado.encode()).decode()
            uri = pyotp.TOTP(secreto).provisioning_uri(name=request.user.username, issuer_name='nuam')
            image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathFillImage)
            buffer = BytesIO()
            image.save(buffer)
            qr = 'data:image/svg+xml;base64,' + base64.b64encode(buffer.getvalue()).decode()
        return render(request, 'cuentas/totp_configurar.html', {'activo': record and record.activo, 'qr': qr, 'secreto': secreto, 'error': error})
    except (DatabaseError, InvalidToken, OSError, ValueError):
        return HttpResponse('Esta opción aún no está disponible. Contacta al administrador.', status=503)


class ExigirAutenticador:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and request.session.get('_auth_user_id') and s.habilitado(request.user) and request.session.get(s.VERIFICADO) != request.user.get_session_auth_hash():
            logout(request)
            return redirect('cuentas:ingresar')
        return self.get_response(request)
