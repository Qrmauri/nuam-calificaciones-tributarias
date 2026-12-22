# F5 — Integración y validación en QA de Dante

> **Actualización del 22/12/2026:** el QA automatizado en el servidor de Dante
> aprobó `main 58870f3` (84 comprobaciones; el bloqueo por cinco intentos quedó
> sin ejecutar allí). Siguen pendientes el autenticador con teléfono real, Gmail,
> tablet y teléfono físicos y la etiqueta final. El texto que sigue conserva lo
> registrado el 19/12/2026.

Preparación del 19/12/2026. La candidata reúne los PR #15 (CSP), #17 (OTP) y
#19 (formularios y teclado), conservando sus commits y los créditos del grupo.
La instalación y las capturas en QA siguen pendientes: Mauricio no dispone de
acceso al servidor. No se ha publicado la etiqueta final `v0.7.0`.

La decisión confirmada por Mauricio es conservar fechas históricas válidas,
incluidas las anteriores a 1990. Ese mínimo queda documentado como propuesta de
nuam, sin bloquear ingreso manual ni CSV. Los enteros incorrectos se rechazan
sin cambiar lo pegado; por ejemplo, `-1.5e3` no se transforma en `153`.

## 1. Antes de instalar — Dante

- Registrar servidor, URL, commit instalado, nombre del proyecto Compose y archivos
  de configuración utilizados. El nombre debe conservarse para reutilizar las
  redes y volúmenes actuales. Los ejemplos siguientes usan marcadores, no datos QA.
- Conservar los `.env`, usuarios, datos y volúmenes. Tener respaldo de Oracle,
  informes MongoDB y configuración, con un procedimiento de recuperación conocido.
  No ejecutar seed, regenerar claves, `down -v` ni migraciones `--fake`.
- Coordinar que no haya otro despliegue, migración o runner temporal simultáneo.
- Preparar SMTP real en el `.env` privado, sin subir credenciales a GitHub/Drive.
  Usar las variables de `.env.example` y `docs/AUTENTICACION_OTP.md`.
- Identificar las cuentas ADMIN activas y sus destinatarios controlados. La
  migración invalida sus sesiones anteriores; el nuevo ingreso exige OTP. Sin
  correo y envío preparados no podrán completar el ingreso. No desactivar OTP
  ni crear una ruta de acceso alternativa para sortear esta preparación.
- Verificar el proxy/túnel existente con Dante. No activar `NUAM_HTTPS` a ciegas:
  requiere certificado válido y control de `X-Forwarded-Proto`. ALLOWED_HOSTS lleva
  hosts sin esquema; CSRF_TRUSTED_ORIGINS lleva orígenes con `https://`.

## 2. Obtener el código — Linux

Desde el clon que ya usa QA, con el árbol de trabajo limpio:

```bash
git status --short --branch
git fetch origin --tags
git switch main
git pull --ff-only
git rev-parse HEAD
```

Guardar el SHA completo que se va a probar. Si hay cambios locales o commits
divergentes, detenerse y conservarlos; no usar reset forzado ni sobrescribirlos.

Construir la misma invocación de Compose que ya administra QA. Ejemplo Bash para
un Oracle externo (sustituir PROYECTO_ACTUAL por el nombre confirmado):

```bash
dc=(docker compose --project-name PROYECTO_ACTUAL --env-file .env -f compose.yaml)
```

Solo si QA ya utiliza el perfil Oracle Free de este repositorio:

```bash
dc=(docker compose --project-name PROYECTO_ACTUAL --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml --profile oracle-local)
```

No cambiar de modalidad Oracle ni crear una base nueva para actualizar. Si QA
usa otros archivos o parámetros, Dante debe conservarlos y adaptar esta guía.

```bash
"${dc[@]}" ps
```

La salida debe corresponder a los servicios existentes. Si está vacía o no
coincide con QA, revisar el proyecto/configuración antes de continuar.

## 3. Construir, migrar y preparar ADMIN

Con las bases existentes disponibles y la web coordinada para mantenimiento:

```bash
"${dc[@]}" build web
"${dc[@]}" run --rm --no-deps web python manage.py migrate --noinput
"${dc[@]}" run --rm --no-deps web python manage.py migrate --check --noinput
```

Se aplica, entre otras pendientes reales, `cuentas.0004`: un campo en Usuario y
la tabla CODIGO_OTP. No se reemplaza Usuario ni se reinicia el esquema. Oracle no
revierte DDL como una transacción tributaria: si una migración se interrumpe,
detenerse, registrar el error sin secretos y revisar el estado antes de reintentar.

Para un ADMIN antiguo que necesite correo, antes de poner en servicio la web:

```bash
"${dc[@]}" run --rm --no-deps web python manage.py configurar_correo_otp --usuario ADMIN_EXISTENTE --correo CORREO_CONTROLADO
```

Sustituir ambos marcadores. El comando no crea usuarios ni cambia claves: registra
el cambio de correo y su auditoría juntos en Oracle. Revisar los demás ADMIN para
evitar que queden sin destinatario. Preparar la credencial SMTP solo en el servidor.

```bash
"${dc[@]}" up -d --no-deps web
"${dc[@]}" exec -T web python manage.py check_connections --json
"${dc[@]}" exec -T web python manage.py migrate --check --noinput
"${dc[@]}" images web
```

`check_connections` debe indicar Oracle y MongoDB OK. Registrar el ID/digest de
la imagen instalada, el SHA y `/health/live/` con versión 0.7.0. La respuesta de
salud por sí sola no certifica las bases ni la entrega SMTP. La imagen se construye
en QA: no se ha publicado en un registro remoto para descargarla sin construir.

## 4. Casos y capturas — sin códigos ni credenciales visibles

Registrar por caso: fecha/hora y zona, servidor/URL, SHA, imagen, usuario ficticio,
rol, esperado, obtenido, estado y nombre del archivo. No capturar `.env`, cabeceras
Cookie/Authorization, claves, el contenido del código ni datos tributarios reales.

| Caso | Qué verificar | Evidencia a guardar |
| --- | --- | --- |
| QA-00 | Versión 0.7.0, migraciones al día, Oracle/MongoDB OK | Salud y resultados de comandos, sin secretos. |
| A1-01 | ADMIN con contraseña válida sigue sin acceso hasta el OTP correcto | Pantalla de verificación con el campo vacío y cuenta ya iniciada después de verificar; código oculto. |
| A1-02 | Código incorrecto, vencido, reutilizado y cinco errores no autentican | Mensaje genérico y resultado; para vencimiento, dejar pasar los diez minutos. |
| A1-03 | Reenvío antes de 60 s se rechaza; un nuevo código invalida el anterior | Resultado del reenvío y comprobación sin fotografiar el código. |
| A1-04 | Cuenta desactivada/cambio de acceso invalida un desafío previo | Denegación con cuenta ficticia y contexto de la prueba. |
| A1-05 | Entrega SMTP real y spam; error de envío no abre sesión ni muestra un 500 | Resultado de recepción sin código ni datos privados y respuesta genérica si falla. |
| P-01 | OPERADOR/REVISION conservan permisos y corredor; ADMIN selecciona contexto | Una captura por perfil y una denegación de acceso ajeno. |
| C-01 | Manual y CSV aceptan fecha válida 31-12-1989 y rechazan 30-02-1989 | Vista previa/errores y comparación con el resultado esperado. |
| C-02 | Pegar `-1.5e3` en un entero no lo cambia a `153`; corregirlo permite continuar | Campo y error visible, antes de guardar datos. |
| PF/PS | Repetir PF-01, PF-02, PS-01 y PS-02 con las plantillas de esta versión | Previas, rechazos, confirmación/auditoría e aislamiento; datos ficticios. |
| CSP-01 | Cabecera CSP y ningún recurso necesario bloqueado en login, OTP, manual, CSV y auditoría | Consola y cabecera de respuesta, sin cookies ni información privada. |
| T-01 | Tab, Shift+Tab, Enter, ayuda y Esc; atajos por perfil | Resultado y navegador; en Linux comprobar si Alt+número lo intercepta el navegador. |

No presentar un caso como aprobado por tener solo la captura de la pantalla
inicial. Adjuntar el resultado y contrastarlo con lo esperado. Usar la checklist
extendida de `REVISION_FORMULARIOS.md` para C01–C13, L01–L07 y T01–T09.

## 5. Cerrar F5 y publicar la etiqueta — solo tras evidencia QA

1. Subir capturas y resultados a Drive, con enlace al SHA probado. Separar las
   pruebas automáticas locales de las ejecutadas en QA. No se han generado
   capturas QA en esta preparación porque no hay acceso al servidor.
2. Registrar fallos y responsables. Lo que no esté implementado/probado queda
   pendiente o como trabajo futuro; la aceptación tributaria sigue siendo de nuam.
3. Confirmar que el commit probado está integrado en main y que los PR quedan
   incorporados. No etiquetar otro commit posterior sin verificar sus cambios.
4. Comprobar que no existe `v0.7.0`; nunca reemplazar ni forzar una etiqueta ajena.
   Desde un clon autorizado, sustituyendo SHA_PROBADO por el SHA completo:

```bash
git fetch origin --tags
git ls-remote --tags origin refs/tags/v0.7.0
git merge-base --is-ancestor SHA_PROBADO origin/main
git tag -a v0.7.0 SHA_PROBADO -m "nuam v0.7.0: integracion validada; evidencia QA adjunta"
git push origin refs/tags/v0.7.0
```

Estos comandos son el paso final pendiente, no evidencia de que la etiqueta ya
exista. La tarjeta puede cerrarse cuando estén la integración, las pruebas QA,
las capturas/resultados y la etiqueta del mismo commit, junto con la nota Eval 4.
