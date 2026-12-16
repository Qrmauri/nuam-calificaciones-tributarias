# Seguridad de las vistas

Resume las medidas del issue #13 incluidas en este cambio y lo que queda pendiente.
Las pruebas están en `tests/test_seguridad_https_a11y.py` y no usan Oracle ni MongoDB.

La política de contenido (CSP), `Referrer-Policy` y `Cross-Origin-Opener-Policy`
se agregan en el PR #15 y no forman parte de este cambio.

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
- `DJANGO_ALLOWED_HOSTS` y `DJANGO_CSRF_TRUSTED_ORIGINS` deben incluir el
  dominio real con `https://`.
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

## Pendientes declarados

- **Cifrado en reposo.** Depende de Oracle (por ejemplo, TDE) y de cómo se
  administre la base en producción. No se implementa en este repositorio.
- **HTTPS real.** En local no hay certificado. `NUAM_HTTPS` deja la aplicación
  lista, pero falta el proxy TLS y el dominio del despliegue.
- **Prueba que proteja la CSP.** Cuando el PR #15 esté en `main`, agregar una
  prueba que falle si una plantilla usa `<style>`, `style=`, `<script>` sin `src`
  o atributos `on...=`.

Quedan fuera de este cambio, por ser decisiones del equipo: el registro de
accesos denegados y los permisos del OPERADOR.
