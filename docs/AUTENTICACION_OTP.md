# A1: verificación de acceso por correo (0.7.0)

Este documento describe el flujo de correo. En la extensión
[Google Authenticator](AUTENTICADOR_TOTP.md), una cuenta enrolada usa TOTP en su
lugar; las demás conservan las reglas de correo descritas aquí.

Rama `feature/auth-2fa`. Este cambio no incluye A2 (cambio de contraseña,
contraseña temporal, mínimo 12 caracteres) ni A3 (eventos de acceso en auditoría).
Su integración y despliegue requieren la revisión del grupo.

## Contrato conservado

Se mantiene `cuentas.Usuario`, `AUTH_USER_MODEL`, el ingreso por **usuario y
contraseña**, `REVISION` y `/cuenta/ingresar/`. El correo existente del usuario es
el destino del código, no un identificador nuevo. No se cambian permisos,
corredores, cálculos ni CSV. La ruta compatible `/login/` usa el mismo flujo.

El ejemplo del MD proponía sustituir Usuario y resetear migraciones. No se aplica:
ya existe un esquema Oracle con datos. Solo se agrega `otp_habilitado` y la tabla
`CODIGO_OTP`, con migración incremental `cuentas.0004`. La migración invalida las
sesiones ADMIN anteriores incrementando su versión de acceso; no cambia claves,
roles ni corredores. El rollback de la migración no vuelve a habilitar sesiones.

## Flujo y reglas

1. Validar la contraseña con el backend de bloqueo existente.
2. ADMIN siempre requiere OTP. OPERADOR y REVISION lo requieren cuando ADMIN
   activa la opción en Administración → Usuarios. El formulario no permite
   elegir corredor; se conserva la asignación por sesión validada.
3. Antes de verificar solo hay una sesión anónima con un identificador de desafío.
   No existe `_auth_user_id` ni contexto tributario. La sesión se renueva al
   empezar el desafío y al hacer `login()`.
4. Código ASCII de seis dígitos, generado con `secrets`, guardado con hash Django,
   válido durante 10 minutos y con cinco intentos como máximo, incluidos formatos
   incorrectos. Un solo uso. El código no se guarda en la sesión ni en auditoría.
5. Una fila por usuario en Oracle. Bloquear Usuario antes de emitir o consumir
   serializa los workers; dos verificaciones simultáneas solo consumen una vez.
6. Reenvío mediante POST con CSRF, como máximo uno cada 60 segundos por cuenta.
   El límite también se aplica a nuevos ingresos por contraseña y otros navegadores.
   Cada emisión cambia el identificador e invalida la anterior. Solo la sesión
   que inició ese desafío puede reenviarlo. El plazo de 60 segundos también aplica
   si el envío falla. Después de caducar se vuelve a ingresar con contraseña.
7. Al verificar se revalida cuenta activa, bloqueo, correo, versión y hash de
   sesión (contraseña). Un cambio de acceso/clave invalida el desafío anterior.
8. SMTP se ejecuta fuera del bloqueo Oracle, con timeout. Solo se habilita el
   desafío cuando el backend confirma envío. Error de SMTP o envío cero: mensaje
   genérico, sin autenticar y sin mostrar excepción, código o credenciales.
   Confirmación del backend no garantiza entrega a la bandeja: revisar spam y QA.
9. Solo después de consumir se llama a `login()` y se fija el corredor desde la
   cuenta. `next` se valida; no se repiten confirmaciones POST ni destinos externos.

No se promete resistencia al phishing: correo OTP es un refuerzo del acceso,
no reemplaza TLS ni la protección del buzón. Logs de intentos de acceso, retención
programada y mecanismos de recuperación de segundo factor corresponden a trabajo
posterior; no hay una ruta alternativa que omita el OTP obligatorio de ADMIN.

## Preparar una instalación existente

No ejecutar estos pasos sobre datos de trabajo sin coordinar el despliegue.
Conservar `.env`, `.env.oracle.local`, los usuarios y los volúmenes. No usar seed,
`--fake`, resets de migraciones ni `docker compose down -v`.

1. Completar SMTP en el `.env` privado usando `.env.example` como referencia:

   ```dotenv
   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   EMAIL_HOST=<servidor SMTP autorizado>
   EMAIL_PORT=587
   EMAIL_HOST_USER=<cuenta remitente>
   EMAIL_HOST_PASSWORD=<credencial privada del servicio>
   EMAIL_USE_TLS=true
   EMAIL_USE_SSL=false
   EMAIL_TIMEOUT=10
   DEFAULT_FROM_EMAIL=<remitente autorizado>
   ```

   Si el proveedor requiere SSL directo, usar su puerto, SSL=true y TLS=false.
   No combinar ambas opciones. No incluir estos valores en un PR o captura.
   Compose transmite estas variables únicamente a web, no a Oracle/MongoDB.

2. Preparar la imagen 0.7.0 y aplicar migraciones una sola vez con el procedimiento
   habitual de la instalación. Para Oracle local: `scripts/oracle_local.ps1 up`,
   después `scripts/oracle_local.ps1 migrate`. Hasta preparar correo y SMTP, los
   ADMIN no podrán completar el nuevo ingreso. Coordinar una ventana y comprobar
   previamente los destinatarios ADMIN en la instalación anterior.
3. Si un ADMIN antiguo no tiene correo, ejecutar en el contenedor web actualizado:

   ```text
   python manage.py configurar_correo_otp --usuario <admin-existente> --correo <correo-controlado>
   ```

   Requiere acceso operativo al servidor. Solo modifica un ADMIN activo existente,
   no crea usuarios ni cambia claves. Correo, versión y auditoría se confirman
   juntos en Oracle. La auditoría identifica el origen como comando de preparación.
4. Ingresar con contraseña y probar el correo real. Con ADMIN ya autenticado,
   registrar nombre/correo y activar OTP opcional para las cuentas acordadas.

En pruebas se usa `django.core.mail.backends.locmem.EmailBackend`. No envía correos;
el buzón solo existe en memoria dentro del proceso y las pruebas leen `mail.outbox`.
Sirve para pruebas automatizadas, no para obtener códigos desde otra consola o
entre workers. No se habilitan los backends de consola o archivo, porque imprimirían
códigos en logs. No hay código fijo, buzón público ni pantalla para consultar OTP.

## Verificación

Desde la raíz, con las dependencias fijadas:

```powershell
python manage.py test tests --settings=tests.settings --noinput
node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs
python scripts/check_compose.py --oracle-local
.\scripts\oracle_local.ps1 test
```

El último comando crea y elimina un esquema Oracle temporal, con MongoDB real;
no ejecutar dos runners con el mismo usuario de pruebas. Nuevos casos en
`tests/test_otp.py` y `oracle_tests/test_otp.py`: contraseña sin acceso, código válido,
hash, cero inicial, caducidad, cinco errores, repetición, reenvío y otros navegadores,
desactivación/cambios de acceso, bloqueo previo, fallo SMTP, CSRF, destinos seguros,
consumo concurrente y comando de correo con rollback si falla la auditoría.

El 22/12/2026 el QA automatizado de Dante aprobó `main 58870f3`, con roles,
corredores y código recibido en Mailpit. Pendiente QA del grupo: envío SMTP real
(Gmail) y spam, usabilidad de la pantalla, TLS/proxy y cookies de despliegue; registrar versión,
usuario, fecha y resultados. Las pruebas locales no acreditan pruebas en QA de Dante.

Referencias técnicas: [autenticación Django](https://docs.djangoproject.com/en/5.2/topics/auth/default/)
y [correo y backend en memoria](https://docs.djangoproject.com/en/5.2/topics/email/).
