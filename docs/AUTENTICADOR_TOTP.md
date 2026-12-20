# Google Authenticator (TOTP)

Cambio del PR #21, preparado desde main `0095b2d`. Mauricio autorizó su
integración a `main` para compartirlo con el grupo. La revisión posterior del
equipo, el enrolamiento con teléfono y la validación en QA siguen pendientes.
La demo local anterior es una copia independiente; no se trasladan sus claves,
QR, registros de enrolamiento, respaldos ni credenciales a este repositorio.

## Comportamiento

- Cada cuenta puede configurar su teléfono desde **Mi cuenta → Configurar Google
  Authenticator**, confirmando su contraseña actual y un primer código del teléfono.
  El QR por sí solo no activa el segundo factor. Nombre en la aplicación: **nuam**.
- Las cuentas configuradas ingresan con contraseña y TOTP, en lugar del código
  por correo. Las demás conservan su método anterior: correo obligatorio para
  ADMIN, opcional para OPERADOR/REVISION según su configuración vigente.
- No se sustituyen Usuario ni AUTH_USER_MODEL. No cambian roles, permisos,
  selección de corredor, fórmulas, CSV ni las transacciones tributarias.
- Código de seis dígitos, período de 30 segundos y ventana de un paso por reloj.
  El contador ya aceptado se rechaza, incluso desde otro navegador. Esperar un
  código nuevo después de activar o verificar. El desafío de acceso vence en diez
  minutos. Cinco fallos bloquean quince minutos por cuenta; volver a ingresar no
  reinicia el límite. Continúa aplicándose el bloqueo de contraseña existente.
- El secreto pendiente vence en diez minutos y el QR solo se muestra en la sesión
  que confirmó la contraseña. Las pantallas no se almacenan en caché. No se envía
  el secreto a servicios de QR externos ni se registra en logs o auditoría.
- Alta, baja y recuperación incrementan la versión de acceso, invalidan sesiones
  anteriores y se auditan en la misma transacción Oracle. Si falla el log, se
  revierte el cambio. Las verificaciones de correo previas quedan invalidadas.

## Preparar una instalación

Coordinar mantenimiento con el responsable. Respaldar Oracle y configuración;
conservar los `.env`, usuarios, claves y volúmenes. No ejecutar seed, borrar
volúmenes ni usar `--fake`. La migración `cuentas.0005` solo agrega
`AUTENTICADOR_TOTP`; no activa ninguna cuenta ni sustituye el modelo de usuario.

1. Instalar las dependencias fijadas de esta rama y generar una clave privada:

   ```powershell
   python -m pip install -r requirements.txt
   python scripts/init_totp_key.py
   ```

   Crea `.secrets/totp/totp.key`. Si existe, la valida y conserva; si es inválida,
   se detiene sin reemplazarla. **Nunca regenerarla para solucionar un error de
   lectura**: restaurar la clave original del respaldo. En Linux, la carpeta final
   debe ser privada (0700). El archivo es legible para el proceso web no-root a
   través del montaje Docker; otros usuarios del host no atraviesan esa carpeta.
   En Windows conservar los permisos privados de la carpeta del usuario.

2. En Windows, `scripts/oracle_local.ps1` incluye automáticamente
   `compose.totp.yaml` cuando existe `.secrets/totp/totp.key`. Para actualizar una
   instalación local ya configurada, sin regenerar claves ni repetir seed:

   ```powershell
   .\scripts\oracle_local.ps1 up
   .\scripts\oracle_local.ps1 migrate
   .\scripts\oracle_local.ps1 check
   ```

   Antes de recrear servicios, comprueba el montaje de los contenedores web,
   incluidos los detenidos. Si falta la clave original o el montaje usa otra ruta,
   se detiene sin sustituirla. Cuando inicia con clave crea el marcador local
   `.secrets/totp/required`, sin secretos, para exigirla también tras `down`.
   Conservar juntos clave, marcador y respaldos privados; ninguno se sube a Git.
   Si se borraron todos los archivos privados y los contenedores, el script no
   puede deducir el enrolamiento guardado en Oracle: restaurar la configuración
   original antes de arrancar. Sin clave ni uso previo detectado, TOTP sigue siendo
   opcional. Este control no valida que un teléfono complete el acceso en QA.

   Si se administra Compose directamente, añadir `-f compose.totp.yaml` a la invocación que YA administra la
   instalación. Mantener nombre del proyecto, archivos `.env` y modalidad Oracle.
   Ejemplo para un Oracle externo; sustituir PROYECTO_ACTUAL por el nombre real:

   ```bash
   dc=(docker compose --project-name PROYECTO_ACTUAL --env-file .env -f compose.yaml -f compose.totp.yaml)
   ```

   Si ya usa Oracle Free del perfil local, conservar también sus argumentos:

   ```bash
   dc=(docker compose --project-name PROYECTO_ACTUAL --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml -f compose.totp.yaml --profile oracle-local)
   ```

   Verificar con `"${dc[@]}" ps` que corresponde a los servicios existentes.
   El complemento monta la clave como secreto en `/run/secrets/totp_key`; no
   publica puertos Oracle/MongoDB ni cambia el SMTP. Para ejecución nativa,
   `TOTP_KEY_FILE` recibe la ruta absoluta privada del archivo.

3. Con las bases existentes disponibles y la web coordinada para mantenimiento:

   ```bash
   "${dc[@]}" build web
   "${dc[@]}" run --rm --no-deps web python manage.py migrate --noinput
   "${dc[@]}" run --rm --no-deps web python manage.py migrate --check --noinput
   "${dc[@]}" up -d --no-deps web
   "${dc[@]}" exec -T web python manage.py check_connections --json
   ```

   Si una migración Oracle se interrumpe, revisar su estado antes de reintentar;
   Oracle no revierte DDL como una transacción tributaria. No marcarla como aplicada
   sin comprobarla. Verificar desde el contenedor que el archivo es legible sin
   imprimirlo, y comprobar el enrolamiento con una cuenta de pruebas propia.

Sin clave configurada, las cuentas no enroladas mantienen su acceso anterior;
la configuración del autenticador informa que no está disponible. Si una cuenta
ya está enrolada y falta la clave o está corrupta, no se permite saltar a correo:
la verificación falla cerrada. Todas las réplicas que usen la misma base deben
recibir la misma clave privada. Conservarla en un respaldo protegido separado de
la imagen y del código; su recuperación es parte de la operación del servidor.

## Desactivar y recuperar

El propietario de la cuenta puede desactivarlo desde Mi cuenta con su contraseña
y un código nuevo. ADMIN vuelve al correo obligatorio. OPERADOR/REVISION vuelven
a su configuración anterior.

Si se pierde el teléfono, solo el responsable con acceso operativo al servidor
puede restablecerlo, después de comprobar la identidad por un canal del equipo:

```bash
"${dc[@]}" exec -T web python manage.py restablecer_autenticador --usuario USUARIO_EXISTENTE
```

El comando revoca el secreto, invalida sesiones y audita el origen operativo de
la recuperación; no cambia contraseñas ni crea usuarios. No hay recuperación por
correo que permita omitir un TOTP activo, ni códigos de respaldo en esta entrega.
Preparar SMTP y el correo de ADMIN antes de desactivarlo o restablecerlo.

## Verificación y pendientes

`oracle_tests/test_totp.py` prueba enrolamiento, cifrado, sesión del QR, CSRF,
vencimiento, repetición, bloqueo, acceso, corredor, recuperación y atomicidad del
log. Incluye dos consumos simultáneos del mismo código. `tests/test_totp_key.py`
verifica creación y conservación de la clave. Comandos habituales:

```powershell
python manage.py test tests --settings=tests.settings --noinput
python scripts/check_compose.py --oracle-local --totp
.\scripts\oracle_local.ps1 test
```

El runner real utiliza un esquema temporal y una clave efímera, no la clave
privada de la instalación. No ejecutar dos runners con el mismo usuario de prueba.
Ver [RESULTADOS_PRUEBAS.md](RESULTADOS_PRUEBAS.md) para los resultados actuales.

La integración a main se autoriza antes de la revisión QA. Para dar por validado
el despliegue, el equipo debe revisar esta función y comprobar en QA:
enrolamiento con Google Authenticator real, Android/iOS según disponibilidad,
hora del teléfono, reinicio conservando la clave, los tres perfiles, cambio de
permisos, entrega de correo sin TOTP y recuperación autorizada. Guardar SHA,
imagen, fecha, esperado/obtenido y capturas **sin QR, secretos ni códigos**.

En un servidor remoto se requiere HTTPS y un proxy correctamente configurado;
esta función no instala certificados. TOTP no es resistente al phishing ni
sustituye TLS o la seguridad del teléfono. La demo en loopback no acredita QA
de Dante ni preparación para producción. No se cambia la etiqueta v0.7.0.
