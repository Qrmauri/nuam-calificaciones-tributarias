from datetime import timedelta
from unittest.mock import patch
import secrets
import re

import pyotp
from django.core import mail
from django.core.management import call_command
from django.db import DatabaseError
from django.test import TestCase, Client, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from cuentas.models import Usuario, Corredor
from auditoria.models import LogOperacion
from cuentas.models import AutenticadorTOTP
from cuentas import totp as s


class AutenticadorTests(TestCase):
    def setUp(self):
        self.password = secrets.token_urlsafe(24)
        self.user = Usuario.objects.create_user('totp_ficticio', password=self.password, rol='ADMIN', email='totp@example.invalid')
        self.now = timezone.now().replace(microsecond=0)
        self.client = Client()

    def preparar(self):
        self.assertTrue(s.preparar(self.user, self.password))
        record = AutenticadorTOTP.objects.get(usuario=self.user)
        secret = s.cifrador().decrypt(record.pendiente_cifrado.encode()).decode()
        return record, pyotp.TOTP(secret)

    def activar(self):
        record, totp = self.preparar()
        with patch('cuentas.totp.timezone.now', return_value=self.now):
            self.user = s.activar(self.user, totp.at(self.now))
        self.assertIsNotNone(self.user)
        return totp

    def test_preparacion_no_activa_ni_guarda_secreto_en_claro(self):
        record, totp = self.preparar()
        self.assertFalse(record.activo)
        self.assertNotEqual(record.pendiente_cifrado, totp.secret)
        self.assertFalse(s.habilitado(self.user))

    def test_preparacion_exige_password_y_limita_intentos(self):
        for _ in range(5):
            self.assertFalse(s.preparar(self.user, 'incorrecta'))
        self.assertFalse(s.preparar(self.user, self.password))
        self.assertEqual(AutenticadorTOTP.objects.get(usuario=self.user).errores, 5)

    def test_activacion_auditada_sin_secretos_e_invalida_sesiones(self):
        version = self.user.version_acceso
        totp = self.activar()
        self.assertEqual(self.user.version_acceso, version + 1)
        log = LogOperacion.objects.get(usuario=self.user)
        self.assertEqual(log.despues['origen'], 'TOTP_ACTIVADO')
        self.assertNotIn(totp.secret, str(log.despues))

    def test_error_auditoria_revierte_activacion(self):
        record, totp = self.preparar()
        with patch('cuentas.totp.AuditoriaService.registrar_administrativa', side_effect=DatabaseError), self.assertRaises(DatabaseError):
            s.activar(self.user, totp.now())
        record.refresh_from_db()
        self.assertFalse(record.activo)

    def test_qr_pendiente_vencido_no_se_activa(self):
        record, totp = self.preparar()
        record.pendiente_hasta = timezone.now() - timedelta(seconds=1)
        record.save()
        self.assertIsNone(s.activar(self.user, totp.now()))

    def test_codigo_aceptado_no_se_repite(self):
        totp = self.activar()
        now = self.now + timedelta(seconds=30)
        datos = s.iniciar(self.user)
        with patch('cuentas.totp.timezone.now', return_value=now):
            self.assertIsNotNone(s.verificar(datos, totp.at(now)))
            self.assertIsNone(s.verificar(datos, totp.at(now)))

    def test_cinco_errores_bloquean_incluso_con_nuevo_desafio(self):
        totp = self.activar()
        for _ in range(5):
            self.assertIsNone(s.verificar(s.iniciar(self.user), 'no'))
        with patch('cuentas.totp.timezone.now', return_value=self.now + timedelta(seconds=30)):
            self.assertIsNone(s.verificar(s.iniciar(self.user), totp.at(self.now + timedelta(seconds=30))))

    def test_cambio_password_invalida_desafio(self):
        totp = self.activar()
        datos = s.iniciar(self.user)
        self.user.set_password(secrets.token_urlsafe(24))
        self.user.save()
        self.assertIsNone(s.verificar(datos, totp.now()))

    def test_cuenta_desactivada_no_autentica(self):
        totp = self.activar()
        datos = s.iniciar(self.user)
        Usuario.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertIsNone(s.verificar(datos, totp.now()))

    def test_desafio_vencido(self):
        totp = self.activar()
        datos = s.iniciar(self.user)
        datos['hasta'] = 0
        self.assertIsNone(s.verificar(datos, totp.now()))

    def test_ingreso_totp_sin_correo_y_sin_acceso_hasta_codigo(self):
        totp = self.activar()
        mail.outbox = []
        response = self.client.post(reverse('cuentas:ingresar'), {'username': self.user.username, 'password': self.password})
        self.assertEqual(response.url, reverse('cuentas:verificar-autenticador'))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertNotIn('corredor_id', self.client.session)
        self.assertEqual(len(mail.outbox), 0)
        now = self.now + timedelta(seconds=30)
        with patch('cuentas.totp.timezone.now', return_value=now):
            response = self.client.post(reverse('cuentas:verificar-autenticador'), {'codigo': totp.at(now)})
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(self.client.session['corredor_id'])
        self.assertEqual(self.client.get(reverse('cuentas:cuenta')).status_code, 200)

    def test_sin_totp_conserva_correo(self):
        response = self.client.post(reverse('cuentas:ingresar'), {'username': self.user.username, 'password': self.password})
        self.assertEqual(response.url, reverse('cuentas:verificar-otp'))

    def test_login_compatible_tambien_exige_totp(self):
        self.activar()
        response = self.client.post('/login/', {'username': self.user.username, 'password': self.password})
        self.assertEqual(response.url, reverse('cuentas:verificar-autenticador'))

    def test_sesion_sin_verificacion_no_entra(self):
        self.activar()
        self.client.force_login(self.user)
        session = self.client.session
        session['corredor_id'] = None
        session.save()
        self.assertEqual(self.client.get(reverse('cuentas:cuenta')).status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_csrf_y_configuracion_ajena(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse('cuentas:verificar-autenticador'), {'codigo': '123456'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('cuentas:configurar-autenticador')).status_code, 404)
        self.client.force_login(self.user)
        session = self.client.session
        session['corredor_id'] = None
        session.save()
        response = self.client.post(reverse('cuentas:configurar-autenticador'), {'accion': 'preparar', 'password': self.password, 'usuario': 99999})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data:image/svg+xml;base64,')
        self.assertContains(response, 'No lo compartas')
        self.assertEqual(AutenticadorTOTP.objects.get().usuario_id, self.user.pk)
        self.assertIn('no-store', response['Cache-Control'])
        other = Client()
        other.force_login(self.user)
        session = other.session
        session['corredor_id'] = None
        session.save()
        self.assertNotContains(other.get(reverse('cuentas:configurar-autenticador')), 'data:image/svg+xml;base64,')

    def test_desactivar_requiere_password_y_codigo_y_es_auditado(self):
        totp = self.activar()
        now = self.now + timedelta(seconds=30)
        with patch('cuentas.totp.timezone.now', return_value=now):
            self.assertIsNone(s.desactivar(self.user, 'incorrecta', totp.at(now)))
            self.assertIsNotNone(s.desactivar(self.user, self.password, totp.at(now)))
        self.assertFalse(s.habilitado(self.user))
        self.assertEqual(LogOperacion.objects.filter(usuario=self.user).count(), 2)

    def test_correo_anterior_no_evade_autenticador(self):
        self.activar()
        from cuentas.otp import PENDIENTE
        session = self.client.session
        session[PENDIENTE] = {'usuario': self.user.pk, 'identificador': 'ficticio'}
        session.save()
        response = self.client.get(reverse('cuentas:verificar-otp'))
        self.assertEqual(response.url, reverse('cuentas:ingresar'))
        self.assertNotIn(PENDIENTE, self.client.session)

    def test_recuperacion_por_servidor_revoca_y_audita_sin_cambiar_password(self):
        from io import StringIO
        self.activar()
        password_hash = self.user.password
        old_hash = self.user.get_session_auth_hash()
        call_command('restablecer_autenticador', usuario=self.user.username, stdout=StringIO())
        self.user.refresh_from_db()
        self.assertFalse(s.habilitado(self.user))
        self.assertEqual(self.user.password, password_hash)
        self.assertNotEqual(self.user.get_session_auth_hash(), old_hash)
        self.assertEqual(LogOperacion.objects.get(usuario=self.user, despues__origen='TOTP_RECUPERACION_LOCAL').entidad, 'USUARIO')

    def test_falta_clave_no_habilita_correo_para_cuenta_totp(self):
        self.activar()
        response = self.client.post(reverse('cuentas:ingresar'), {'username': self.user.username, 'password': self.password})
        self.assertEqual(response.url, reverse('cuentas:verificar-autenticador'))
        with override_settings(TOTP_KEY_FILE='/no/existe/totp.key'):
            response = self.client.post(reverse('cuentas:verificar-autenticador'), {'codigo': '123456'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_operador_totp_solo_hereda_corredor_de_su_cuenta(self):
        a = Corredor.objects.create(nombre='Corredor TOTP A')
        b = Corredor.objects.create(nombre='Corredor TOTP B')
        self.user = Usuario.objects.create_user('totp_operador', password=self.password, rol='OPERADOR', corredor=a)
        totp = self.activar()
        self.client.post(reverse('cuentas:ingresar'), {'username': self.user.username, 'password': self.password, 'corredor_id': b.pk})
        now = self.now + timedelta(seconds=30)
        with patch('cuentas.totp.timezone.now', return_value=now):
            self.client.post(reverse('cuentas:verificar-autenticador'), {'codigo': totp.at(now), 'corredor_id': b.pk})
        self.assertEqual(self.client.session['corredor_id'], a.pk)


class ConsumoSimultaneoTests(TransactionTestCase):
    def test_mismo_codigo_solo_autentica_una_vez(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        password = secrets.token_urlsafe(24)
        user = Usuario.objects.create_user('totp_concurrente', password=password, rol='ADMIN', email='c@example.invalid')
        s.preparar(user, password)
        record = AutenticadorTOTP.objects.get(usuario=user)
        totp = pyotp.TOTP(s.cifrador().decrypt(record.pendiente_cifrado.encode()).decode())
        now = timezone.now()
        with patch('cuentas.totp.timezone.now', return_value=now):
            user = s.activar(user, totp.at(now))
        now += timedelta(seconds=30)
        datos, token = s.iniciar(user), totp.at(now)
        barrera = Barrier(2)
        def consumir():
            try:
                barrera.wait(timeout=20)
                return s.verificar(datos, token) is not None
            finally:
                connections.close_all()
        with patch('cuentas.totp.timezone.now', return_value=now), ThreadPoolExecutor(max_workers=2) as executor:
            resultados = list(executor.map(lambda _: consumir(), range(2)))
        self.assertEqual(sum(resultados), 1)
