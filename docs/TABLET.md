# Versión tablet y pantallas de acceso (A4)

Rama `feature/tablet`, desde main `581e800`. Solo cambia plantillas y CSS propio; no agrega
JavaScript, librerías, migraciones ni permisos.

## Qué cambia

| Tema | Comportamiento |
| --- | --- |
| Menú lateral | Bajo 1024 px se pliega detrás del botón «Menú». Cierra con Esc, tocando fuera o con «Cerrar menú». Desde 1024 px sigue siempre visible. |
| Tablas | Se desplazan en horizontal dentro de su marco con la primera columna fija. En Calificaciones, la fecha también queda fija desde 1024 px. |
| Formularios | Dos columnas en tablet y una en pantallas de hasta 42rem. |
| Controles | Botones, campos, menú y enlaces de acción de al menos 44 px. Campos con letra de 16 px para que Safari no amplíe la página. |
| Acceso | Ingreso, código por correo, Google Authenticator y formularios de administración (incluida la contraseña) en una tarjeta centrada, con campos y botones grandes. |
| Atajos | En pantallas táctiles sin mouse se ocultan las pistas de teclado. |

El menú usa el atributo HTML `popover` (Chrome/Edge 114, Safari 17 y Firefox 125 o posteriores). En
navegadores anteriores se mantiene el menú superior que ya existía. Es compatible con la CSP: no hay
estilos ni scripts en línea. Las reglas están en `static/css/tablet.css`, que debe cargarse al final.
Se aplican hasta 1180 px de ancho o en pantallas táctiles; a 1440 px con mouse nada cambia.

## Verificación

Chrome sin interfaz, 23 pantallas en 768×1024, 1024×768 y 1180×820, con los tres roles y una copia de
la base: sin desborde horizontal, sin controles de menos de 44 px, primera columna fija y sin errores
en consola. Menú: abrir, Esc con retorno del foco, tocar fuera, botón de cierre y navegación.
Las capturas de escritorio (1440×900) de las 20 pantallas comparadas no cambiaron.
Pruebas automáticas en `tests/test_tablet.py`.

## Pendiente

- Probar en una tablet física (iPad y Android) y en Firefox y Safari.
- El cambio de la propia contraseña (A2) no existe todavía: solo se adaptó el restablecimiento que
  hace ADMIN.
