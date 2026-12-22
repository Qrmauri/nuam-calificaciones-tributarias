# Nota para las láminas — integración v0.7.0

> **Actualización del 22/12/2026:** el QA automatizado en el servidor de Dante
> aprobó `main 58870f3` (84 comprobaciones; el bloqueo por cinco intentos quedó
> sin ejecutar allí). Siguen pendientes el autenticador con teléfono real, Gmail,
> tablet y teléfono físicos y la etiqueta final. El texto que sigue, incluida la
> frase para exponer, es del 19/12/2026.

Preparación del 19/12/2026. Consultar el PR de integración para su estado actual.

**Qué se agregó.** Se reúnen las propuestas de Montserrat sobre CSP, formularios
y teclado (PR #15 y #19), el OTP por correo preparado por Mauricio con Codex
(PR #17) y los créditos ya integrados en el PR #18. Se mantienen Oracle como
fuente de verdad, MongoDB para informes CSV, los permisos y el corredor de sesión.

**Ajustes de integración.** Se conservan las fechas históricas válidas: 1990 es
una propuesta pendiente de nuam, sin bloqueo aplicado. Los enteros pegados se
validan sin transformar silenciosamente su valor. Las pruebas de accesibilidad
se adaptan al nuevo campo de texto con teclado numérico.

**Cómo se probó.** Pruebas automáticas locales con las dependencias fijadas:
184 sin SQL, 159 con Oracle/MongoDB reales en esquema temporal, 14 JavaScript
y revisión Compose aprobadas. El runner eliminó su esquema temporal al terminar.
Estas comprobaciones no equivalen a ejecución en el QA de Dante.

**Qué falta.** Instalación y migración coordinadas por Dante, SMTP y destinatarios
reales, recorrido por rol, casos OTP/CSV/CSP/teclado y capturas/resultados en Drive.
La etiqueta final `v0.7.0` queda pendiente del commit validado en QA. No hubo acceso
al servidor durante esta preparación. A2, A3 y la aceptación tributaria de nuam
no se presentan como completadas por esta integración.

**Frase para exponer.** «Integramos autenticación por código, protección CSP y
mejoras de formularios, conservando las reglas tributarias existentes. Verificamos
la combinación automáticamente en local; declaramos por separado la validación
pendiente en el servidor QA y la aceptación de las reglas por nuam».
