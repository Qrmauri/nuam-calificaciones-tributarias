# Seguridad de las vistas

Resume las medidas del issue #13 incluidas en este cambio y lo que queda pendiente.
Las pruebas están en `tests/test_seguridad_https_a11y.py` y no usan Oracle ni MongoDB.

La integración v0.7.0 incorpora también el PR #15: CSP, `Referrer-Policy` y
`Cross-Origin-Opener-Policy`. Las pruebas están en `tests/test_issue13.py`. La
CSP permite recursos propios y bloquea scripts/estilos en línea, objetos y marcos.
El QA automatizado del 22/12/2026 sobre `main 58870f3` comprobó la CSP en
ingreso, ingreso manual, carga y auditoría; ninguna cabecera acredita por sí sola un despliegue HTTPS real.

## Control de acceso

El código está en `cuentas/control_acceso.py`; las pruebas, en
`tests/test_control_acceso.py` y `oracle_tests/test_control_acceso.py`.

**Denegación por defecto.** Toda ruta exige una sesión, salvo las de
`RUTAS_PUBLICAS`: portada, ingreso, verificación y reenvío de código, cierre de
sesión y `/health/live/`. Los archivos estáticos los sirve WhiteNoise. Una ruta
nueva nace protegida aunque su vista olvide pedir sesión, y una prueba recorre
`urls.py` completo para comprobarlo.

| Situación | Respuesta |
| --- | --- |
| Enlace interno abierto sin cookie de sesión (GET, POST u otro método) | 404, idéntico al de una dirección inexistente |
| Cookie de sesión copiada a otro navegador | El mismo 404, y se cierra esa sesión en el servidor |
| Mismo navegador, con su secreto, pero otro User-Agent | Se cierra la sesión y va al ingreso, con `next` |
| Dirección que no existe, sin sesión | 404 |
| Sesión vencida o cookie desconocida, en cualquier dirección no pública | Al ingreso, con `next` |
| Registro de otro corredor o inexistente, con sesión | 404, igual en ambos casos |
| Rol sin permiso, con sesión | 403 con el mensaje de permisos, exista o no el registro |

**Por qué 404 y no 403.** Un 403 confirma que la dirección existe. Para que no haya
diferencias, la solicitud rechazada recorre el mismo camino que una dirección
inexistente: mismos middlewares, página, cabeceras y cookies. También ocurre si a la
dirección le falta la barra final. Las pruebas comparan la respuesta completa.

**Cookie inventada.** Antes permitía distinguir: una dirección real llevaba al ingreso
y una inexistente daba 404. Ahora ambas llevan al ingreso. Quien tenía una sesión
vencida y escribe mal una dirección ve el 404 después de ingresar.

Al vencer una sesión, la respuesta que lleva al ingreso también borra la cookie.
Si otra pestaña pide después una página interna, recibe el 404 con el enlace al ingreso.

**Sesión ligada al navegador.** Cada ingreso completo (contraseña, código por
correo o autenticador) crea un secreto aleatorio en la cookie `nuam_navegador`:
`HttpOnly`, `SameSite=Lax` y `Secure` cuando lo es la de sesión. La sesión guarda
solo una huella HMAC del secreto y otra del User-Agent. Ambas se comparan en
tiempo constante en cada solicitud, antes de usar la cuenta. El secreto cambia en
cada ingreso y se borra al salir. Mientras falta el código no hay sesión
autenticada ni cookie de navegador.

**Sesiones anteriores a esta versión.** No tienen huella y no se pueden comprobar:
se cierran y se pide ingresar de nuevo. No hay migraciones.

**Páginas de error.** El 404 sin sesión dice «No encontramos lo que buscas», ofrece
«Iniciar sesión» y no lleva referencia. El 403 por rol conserva su mensaje, con una
referencia aleatoria. Si los datos de la cuenta cambian durante la sesión, esta se
cierra con un 403 genérico en cualquier dirección. Ambas páginas usan `no-store`.

**Registro.** Cada rechazo deja una línea en el log de `web`, con hora, motivo y
referencia. En los 404 esa referencia es solo interna:

```text
2026-12-22 09:15:02,118 WARNING nuam.seguridad: acceso_denegado ref=7F3A09BC usuario=operador_a metodo=GET ruta=/calificaciones/12/ motivo=otro_navegador
```

Los motivos son `sin_sesion`, `otro_navegador`, `cambio_agente`, `sin_permiso` y
`sesion_invalidada`. No se escriben parámetros, cookies, claves, códigos ni
huellas. La ruta va codificada, así que un salto de línea no puede inventar un
registro. Un formulario rechazado por CSRF conserva su página y lo registra
Django en `django.security.csrf`, sin referencia.

### Límites

- **Copiar todas las cookies.** Quien copie las dos cookies e imite el mismo
  User-Agent entra. El control no protege un equipo comprometido.
- **No reemplaza a HTTPS.** Por HTTP, alguien en la misma red puede leer ambas cookies.
- **Cambiar de User-Agent cierra la sesión.** Ocurre al activar la emulación de
  tablet o «Sitio de escritorio» después de ingresar, o al actualizar el navegador.
  Lleva al ingreso, como una sesión vencida; conviene activarlo antes de ingresar.
  Quien copie las dos cookies a otro tipo de navegador también llega al ingreso, sin entrar.
- Quien tenga una cookie de sesión copiada puede cerrar esa sesión, pero no usarla. La
  respuesta le permite saber que la cookie era válida: recibe 404 en vez de ir al ingreso.
- Las rutas públicas (ingreso, códigos, salida y salud) sí se distinguen.
- Se igualó el contenido de las respuestas, no su tiempo; esa diferencia no se midió.
- El User-Agent por sí solo no identifica un navegador: el control principal es el secreto.

## Cabeceras y cookies vigentes

| Ajuste | Valor |
| --- | --- |
| `X_FRAME_OPTIONS` | `DENY` |
| `SECURE_CONTENT_TYPE_NOSNIFF` | `True` |
| `SESSION_COOKIE_HTTPONLY` | `True` |
| `SESSION_COOKIE_SAMESITE` | `Lax` |
| Cookie `nuam_navegador` | `HttpOnly`, `SameSite=Lax`, `Secure` igual que la de sesión |

## HTTPS con `NUAM_HTTPS`

Por defecto `NUAM_HTTPS=False`: la aplicación local sigue funcionando por HTTP
en `127.0.0.1`. Con `NUAM_HTTPS=True` se activan:

- `SECURE_SSL_REDIRECT`: redirige HTTP a HTTPS.
- `SESSION_COOKIE_SECURE` y `CSRF_COOKIE_SECURE`: las cookies solo viajan por HTTPS.
- `SECURE_HSTS_SECONDS = 31536000` y `SECURE_HSTS_INCLUDE_SUBDOMAINS`.
- `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`.
- `SECURE_REDIRECT_EXEMPT` para `/health/live/`, que el healthcheck de Compose
  consulta por HTTP dentro del contenedor.

La variable está en `.env.example` y en el servicio `web` de `compose.yaml`.
Antes de activarla en un servidor:

- Debe haber un proxy con certificado TLS delante de Django. El proxy debe
  sobrescribir `X-Forwarded-Proto`; no debe reenviar el valor que mande el cliente.
- `DJANGO_ALLOWED_HOSTS` recibe solo nombres de host, sin esquema ni ruta
  (por ejemplo, `qa.example.invalid`). `DJANGO_CSRF_TRUSTED_ORIGINS` recibe
  orígenes con esquema (por ejemplo, `https://qa.example.invalid`).
  Los ejemplos son marcadores; usar el nombre real autorizado por Dante.
- El navegador recuerda HSTS durante un año, también para los subdominios.
  Activarlo solo en un dominio que vaya a servir siempre HTTPS.

## Accesibilidad

- El ingreso manual ya no repite `id="<campo>_error"`: Django 5.2 lo pone en la
  lista de errores. `aria-describedby` y `static/js/ingreso-manual.js` siguen
  encontrando el mensaje por ese id.
- Los mensajes de `cuentas/base.html` usan `role="alert"` si son de error y
  `role="status"` en los demás casos.
- `--texto-3` pasa a `#596879` (5,26:1 sobre el fondo). El pie de página pasa
  a `#4f6b87` y 12 px (5,11:1). Ambos cumplen WCAG AA (4,5:1).

## Permisos

Las vistas de calificaciones exigen su acción de `cuentas/access.py` al inicio.
`ajustar` pide `INGRESAR` en la vista previa de un ingreso y `MODIFICAR` en una
modificación. Un rol sin permiso recibe 403 antes de que se lea el token.
`confirmar` (alta manual) es la excepción: exige `INGRESAR` dentro de
`services.confirmar_ingreso`. Lo pide en `leer_previa`, antes de abrir el token,
y otra vez con `actor_operativo_bloqueado` dentro de la transacción.

## Bloqueo por intentos fallidos

El ingreso avisa a todos por igual del límite (`LOGIN_MAX_INTENTOS`,
`LOGIN_BLOQUEO_MINUTOS`) y cada bloqueo queda en el log `nuam.seguridad` como
`cuenta_bloqueada usuario_id=… minutos=…`. Límites: alguien puede bloquear a
propósito una cuenta ajena y cerrar su sesión, y no hay límite por origen.

## Pendientes declarados

- **Cifrado en reposo.** Depende de Oracle (por ejemplo, TDE) y de cómo se
  administre la base en producción. No se implementa en este repositorio.
- **HTTPS real.** En local no hay certificado. `NUAM_HTTPS` deja la aplicación
  lista, pero falta el proxy TLS y el dominio del despliegue.
- **Cobertura ampliada de CSP.** Las pruebas de cabeceras del PR #15 están
  incluidas. Quedan el recorrido de navegador por perfil y una guardia estática
  global que detecte `<style>`, `style=`, `<script>` sin `src` o atributos `on...=`
  nuevos; no se presentan como ejecutados por esta integración.

Quedan fuera los permisos del OPERADOR, por ser una decisión del equipo. El registro
de accesos denegados se incorporó después: ver [Control de acceso](#control-de-acceso).

## Segundo paso con autenticador

La rama de Google Authenticator agrega enrolamiento con contraseña y confirmación,
secreto cifrado con una clave privada por instalación, protección del QR por
sesión y sin caché, bloqueo de cinco errores y rechazo de contadores consumidos.
Los cambios de configuración y sus logs son atómicos en Oracle. Se conserva el
flujo de correo para cuentas no enroladas. Ver [configuración, recuperación y
límites](AUTENTICADOR_TOTP.md). Pendientes: revisión del grupo y validación QA
con teléfono, TLS y recuperación real; las pruebas automáticas no sustituyen
estas comprobaciones.
