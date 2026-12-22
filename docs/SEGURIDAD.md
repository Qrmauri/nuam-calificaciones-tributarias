# Seguridad de las vistas

Resume las medidas del issue #13 incluidas en este cambio y lo que queda pendiente.
Las pruebas están en `tests/test_seguridad_https_a11y.py` y no usan Oracle ni MongoDB.

La integración v0.7.0 incorpora también el PR #15: CSP, `Referrer-Policy` y
`Cross-Origin-Opener-Policy`. Las pruebas están en `tests/test_issue13.py`. La
CSP permite recursos propios y bloquea scripts/estilos en línea, objetos y marcos.
La combinación con OTP y formularios requiere pruebas de regresión y recorrido
en QA; ninguna cabecera acredita por sí sola un despliegue HTTPS real.

## Cabeceras y cookies vigentes

| Ajuste | Valor |
| --- | --- |
| `X_FRAME_OPTIONS` | `DENY` |
| `SECURE_CONTENT_TYPE_NOSNIFF` | `True` |
| `SESSION_COOKIE_HTTPONLY` | `True` |
| `SESSION_COOKIE_SAMESITE` | `Lax` |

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

Quedan fuera de este cambio, por ser decisiones del equipo: el registro de
accesos denegados y los permisos del OPERADOR.

## Segundo paso con autenticador

La rama de Google Authenticator agrega enrolamiento con contraseña y confirmación,
secreto cifrado con una clave privada por instalación, protección del QR por
sesión y sin caché, bloqueo de cinco errores y rechazo de contadores consumidos.
Los cambios de configuración y sus logs son atómicos en Oracle. Se conserva el
flujo de correo para cuentas no enroladas. Ver [configuración, recuperación y
límites](AUTENTICADOR_TOTP.md). Pendientes: revisión del grupo y validación QA
con teléfono, TLS y recuperación real; las pruebas automáticas no sustituyen
estas comprobaciones.
