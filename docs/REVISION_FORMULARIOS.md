# Revisión de entradas de los formularios

Rama `feature/revision-formularios`, desde `main` 9296b9c (17/12/2026; el único
cambio después de b48b036 es documentación). Responde a los hallazgos de la
presentación: largo por campo, campos numéricos, fecha de pago, mensaje genérico
en el ingreso, navegación con teclado y atajos entre pantallas.

## Qué cambió

| Tema | Cambio | Dónde |
|---|---|---|
| Validadores reutilizables | `solo_digitos` (`\A[0-9]+\Z`), `validar_rut` (sin puntos, con guion, módulo 11) y `EnteroEstricto` (entero solo con dígitos; rechaza `12.0`, `+12`, `1_000`, `1e3`). | `config/validadores.py` |
| Enteros como texto numérico | `ejercicio` (4 dígitos exactos), `valor_historico` y `numero_dividendo` (hasta 10) usan `EnteroEstricto`: `inputmode="numeric"`, `pattern`, `maxlength` y `data-solo-numeros`. | `calificaciones/forms.py` |
| Montos y factores | `DecimalEstricto` agrega `maxlength` = dígitos + 1 (montos 19, factores 10, factor de actualización 19) e `inputmode="decimal"`. El factor de actualización pasa a texto decimal como los factores y la coma se normaliza a punto antes de enviar (antes el servidor la rechazaba). | `calificaciones/forms.py`, `calificaciones/templatetags/manual_ui.py`, `static/js/ingreso-manual.js` |
| Fecha de pago | Fecha real y no posterior a hoy (`timezone.localdate()`, hora de Chile), sin mínimo. Regla del grupo del 22/12/2026, por validar con nuam. Se valida en el servidor en ingreso manual y CSV, al previsualizar y al confirmar; el `max` del navegador es solo ayuda. | `calificaciones/forms.py` |
| Solo números al escribir | Valida y señala errores sin modificar el número pegado; `-1.5e3` no se convierte en `153`. | `static/js/formularios.js` |
| Mensaje genérico | "Error de inicio de sesión." para usuario inexistente, clave incorrecta, cuenta inactiva o bloqueada. Contraseña con `max_length` 128, igual que al crearla. El error se anuncia con `role="alert"`. | `cuentas/forms.py`, `cuentas/templates/cuentas/ingreso.html` |
| Atajos | Alt+1 Inicio (Mi cuenta), Alt+2 Calificaciones, Alt+3 Nueva calificación (OPERADOR y ADMIN), Alt+4 Usuarios (ADMIN), Alt+/ o ? ayuda, Esc cierra. Pista visible en el menú, `aria-keyshortcuts` y botón "Atajos de teclado" en la cabecera. | `static/js/atajos.js`, `cuentas/templates/cuentas/base.html`, `static/css/integracion.css` |

Los atajos toman sus URL de enlaces `[data-atajo]` que el servidor dibuja según el
rol: un OPERADOR no recibe Alt+4 y REVISION no recibe Alt+3. Cada vista sigue
validando el permiso. Se usa `event.code` (en Mac, Option+número escribe otro
carácter) y no se activan con Ctrl, para que AltGr (Ctrl+Alt en teclados en
español) no los dispare. La ayuda es un `<dialog>` nativo: atrapa el foco, cierra
con Esc y devuelve el foco a donde estaba.

**Navegadores:** en Windows, Alt+número no lo usa Chrome, Edge ni Firefox. En
Linux, Chrome y Firefox usan Alt+1 a Alt+8 para cambiar de pestaña; si choca en
las pruebas, la alternativa es Alt+Shift+número (decisión del equipo).

## Fecha de pago: regla aplicada, por validar con nuam

El 22/12/2026 el grupo decidió rechazar fechas de pago posteriores a hoy (opción
B) con el mensaje «La fecha de pago no puede ser posterior a hoy». El SII pide la
fecha en que el dividendo fue pagado, abonado o puesto a disposición ([DJ 1948,
columna C1](https://www.sii.cl/declaraciones_juradas/suplemento/2025/instruccionesDJ1948.pdf)).
No se impone un mínimo: el corredor registra pagos de meses o años anteriores. No
es una regla confirmada por nuam. Límites:

- Un dividendo anunciado con fecha futura no se puede registrar hasta ese día.
- Un registro ya guardado con fecha futura se puede modificar, anular y
  reactivar en la aplicación (la fecha es parte de la llave y no cambia), pero
  una carga CSV no puede actualizarlo mientras la fecha siga en el futuro.
- La fuente Bolsa no se toca.

Antes, el 19/12/2026, se había decidido no limitar la fecha. Alternativas
evaluadas:

| Opción | Regla | Motivo |
|---|---|---|
| A (mínimo, no aplicado) | Mínimo 01-01-1990, sin máximo | Podría detectar errores de tipeo, pero también bloquear registros históricos válidos; requiere acuerdo de nuam. |
| B (aplicada, sin mínimo) | Hasta hoy (`timezone.localdate()`) | Calza con un dividendo ya pagado, pero rechazaría dividendos anunciados. |
| C | Hasta hoy + N días | El N sería arbitrario. |
| D | Año de la fecha = ejercicio | Depende de si nuam define el ejercicio como año comercial o tributario (pago + 1); si se elige mal, bloquea cargas reales. |

No se impone un mínimo ni una relación con el ejercicio sin una regla acordada.
Ingreso manual y CSV aceptan, por ejemplo, 31-12-1989, y rechazan fechas
imposibles como 30-02-1989 y fechas posteriores a hoy. El formato CSV conserva
DD-MM-AAAA; el campo HTML y el POST manual usan AAAA-MM-DD.

## Campos de cada formulario

| Pantalla | Formulario | Campo | Tipo | Obligatorio | Largo o rango (modelo / formulario) | Navegador |
|---|---|---|---|---|---|---|
| Ingreso | `IngresoForm` | Nombre de usuario | Texto | Sí | 150 / 150 | `maxlength`, `autocomplete=username`, `autofocus` |
| Ingreso | `IngresoForm` | Contraseña | Clave | Sí | 128 / 128 | `maxlength`, `autocomplete=current-password` |
| Ingreso manual y modificar | `IngresoManualForm` | Mercado | Selección | Sí | 3 / opciones | — |
| | | Ejercicio | Entero | Sí | PositiveSmallInteger / 1000–9999, 4 dígitos | `numeric`, `[0-9]{4}`, `maxlength=4` |
| | | Instrumento | Texto alfanumérico | Sí | 50 / 50 | `maxlength` |
| | | Fecha de pago | Fecha | Sí | — / AAAA-MM-DD, rango tributario pendiente (CSV: DD-MM-AAAA) | `type=date`, sin mínimo arbitrario |
| | | Valor histórico | Entero | Sí | PositiveBigInteger / 0–9999999999 | `numeric`, `[0-9]{1,10}`, `maxlength=10` |
| | | Descripción | Texto | Sí | 200 / 200 | `maxlength` |
| | | Número de dividendo | Entero | No (vacío = 0) | PositiveBigInteger / 0–9999999999 | `numeric`, `[0-9]{1,10}`, `maxlength=10` |
| | | Factor de actualización | Decimal ≥ 0 | No (vacío = 0) | Decimal(18,8) / 10 enteros y 8 decimales | `decimal`, `maxlength=19` |
| | | Montos F8–F33 | Decimal ≥ 0 | Sí | Decimal(18,2) / 16 enteros y 2 decimales | `decimal`, `maxlength=19` |
| | | Factores F8–F33 | Decimal 0–1 | Sí | Decimal(9,8) / 8 decimales | `decimal`, `maxlength=10` |
| Ajustar factores | `FactoresFinalesForm` | F8–F33 | Decimal 0–1 | Sí | Decimal(9,8) | `decimal`, `maxlength=10` |
| Calificaciones | `FiltrosForm` | Origen, Mercado | Selección | No | opciones | — |
| | | Ejercicio | Entero | No | 1000–9999 | `numeric`, `[0-9]{4}`, `maxlength=4` |
| | | Instrumento | Texto | No | 50 | `maxlength` |
| Cargas CSV | `SubirCsvForm` | Contenido, Archivo | Selección, archivo | Sí | 1 MiB, `.csv` | `accept=.csv` |
| Auditoría | `FiltrosAuditoriaForm` | Desde, Hasta | Fecha | No | desde ≤ hasta | `type=date` |
| | | Usuario / Instrumento | Texto | No | 150 / 50 | `maxlength` |
| | | Operación, Corredor | Selección | No | opciones | — |
| Administración | `UsuarioAdminForm` | Usuario, Rol, Activa, Contraseñas | Texto, selección, casilla, clave | Según caso | 150; 128 | `maxlength`, `new-password` |
| | `RestablecerClaveForm` | Contraseñas | Clave | Sí | 128 | `maxlength` |
| | `CorredorAdminForm` | Nombre | Texto | Sí | 100 / 100 | `maxlength` |
| | `SeleccionarCorredorForm` | Corredor, Destino | Selección | Corredor no | opciones | — |
| Catálogo | `ConceptoForm` | Concepto | Texto | Sí | 200 / 200 | `maxlength` |

No hay campos de RUT ni de folio en la aplicación; `validar_rut` queda listo y
probado para cuando se agreguen. El código de verificación por correo está en la
rama `feature/auth-2fa` (PR #17), que ya usa 6 dígitos con `RegexField`,
`inputmode="numeric"` y el mensaje "Código inválido o vencido"; esta rama no la toca.

## Teclado

Revisado en las plantillas: sin `tabindex` positivo (solo `0` en tablas con
desplazamiento y `-1` en el resumen de errores), cada campo con su `label`,
botones y enlaces reales, foco visible con `:focus-visible` (`static/css/app.css`)
y Enter envía cada formulario. No había modales; el único es la ayuda de atajos.

## Pruebas automáticas (17/12/2026)

| Comando | Resultado |
|---|---|
| `python manage.py test tests --settings=tests.settings --noinput` | 169 OK (153 anteriores + 16 nuevas en `tests/test_revision_formularios.py`, 2 de ellas de fecha de pago) |
| `node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs tests/atajos.test.cjs` | 13 OK (8 anteriores + 5 nuevas) |
| `.\scripts\oracle_local.ps1 test` | No ejecutado: Docker/Oracle no estaban levantados. `oracle_tests/test_login_lock.py` se actualizó al mensaje nuevo. |
| Revisión en el navegador | No ejecutada por la misma razón; queda en el checklist manual. |

## Checklist de revisión manual

"Automático" indica que una prueba ya lo cubre; igual conviene una captura de
muestra. Resultado y captura se completan a mano. Nombre de captura:
`<#>_<campo>_<detalle>.png`, por ejemplo `C04_instrumento_51.png` (instrumento con
51 caracteres) o `L02_clave_incorrecta.png`. Si falla: ingreso y código,
**Mauricio**; pantallas y teclado, **Dante**.

### Por campo (ingreso manual, CSV, filtros, administración)

| # | Caso | Esperado | Automático | Resultado | Captura | Si falla |
|---|---|---|---|---|---|---|
| C01 | Campo obligatorio vacío | "Este campo es obligatorio." | Sí | | | Dante |
| C02 | Un solo carácter | Se acepta si el tipo lo permite (ejercicio exige 4) | Parcial | | | Dante |
| C03 | Largo máximo exacto (instrumento 50, descripción 200, valor histórico 10) | Se acepta | Sí | | | Dante |
| C04 | Largo máximo + 1 (instrumento 51, descripción 201, monto con 17 enteros) | El navegador no deja escribir; el servidor rechaza | Sí | | | Dante |
| C05 | Letras en ejercicio, valor histórico o dividendo | Se borran al escribir; el servidor rechaza | Sí | | | Dante |
| C06 | Pegar texto largo con espacios y símbolos | Se corta al largo máximo; sin error de servidor | No | | | Dante |
| C07 | Comillas y `<script>` en instrumento o descripción | Se muestra como texto, no se ejecuta | No | | | Dante |
| C08 | Números negativos | Rechazados | Sí | | | Dante |
| C09 | Decimales con coma y con punto (factores y factor de actualización) | Se aceptan; la coma se convierte a punto | Parcial | | | Dante |
| C10 | Ceros a la izquierda (`0007`) | Enteros: se acepta como 7 | Sí | | | Dante |
| C11 | Saltarse el navegador (DevTools: quitar `maxlength`/`pattern`/`min`) | El servidor rechaza | Sí | | | Dante |
| C12 | Fecha de pago 31-12-1989 (manual y CSV) | Se acepta; no hay mínimo aprobado. Una fecha imposible se rechaza. | Sí | | | Dante |
| C13 | Fecha de pago 01-01-1990 y hoy; mañana (manual y CSV) | Se aceptan las dos primeras; mañana se rechaza con «La fecha de pago no puede ser posterior a hoy» | Sí | | | Dante |

### Ingreso

| # | Caso | Esperado | Automático | Resultado | Captura | Si falla |
|---|---|---|---|---|---|---|
| L01 | Usuario inexistente (la app usa nombre de usuario, no correo) | "Error de inicio de sesión." | Sí | | | Mauricio |
| L02 | Usuario existente y clave incorrecta | Mismo mensaje que L01 | Sí | | | Mauricio |
| L03 | Usuario inactivo | Mismo mensaje que L01 | Sí | | | Mauricio |
| L04 | 5 intentos fallidos | Bloqueo de 15 min con el mismo mensaje | Oracle (`oracle_tests/test_login_lock.py`) | | | Mauricio |
| L05 | Código incorrecto (OTP integrado) | "Código inválido o vencido" | Oracle (`oracle_tests/test_otp.py`) | | | Mauricio |
| L06 | Código vencido (OTP integrado) | Mismo mensaje que L05 | Oracle (`oracle_tests/test_otp.py`) | | | Mauricio |
| L07 | Código reutilizado (OTP integrado) | Mismo mensaje que L05 | Oracle (`oracle_tests/test_otp.py`) | | | Mauricio |

### Teclado y atajos (Chrome, Edge y Firefox)

| # | Caso | Esperado | Automático | Chrome | Edge | Firefox | Captura | Si falla |
|---|---|---|---|---|---|---|---|---|
| T01 | Cada pantalla solo con teclado, con Tab y Shift+Tab | Orden lógico, foco siempre visible | Parcial (sin `tabindex` positivo) | | | | | Dante |
| T02 | Enter y Espacio sobre botones; Enter sobre enlaces | Activan la acción | No | | | | | Dante |
| T03 | Enter en un campo de texto | Envía el formulario | No | | | | | Dante |
| T04 | Alt+1, Alt+2 | Inicio y Calificaciones | Sí (teclas y enlaces) | | | | | Dante |
| T05 | Alt+3 como OPERADOR o ADMIN; como REVISION | Abre Nueva calificación; en REVISION no hace nada | Sí (enlaces por rol) | | | | | Dante |
| T06 | Alt+4 como ADMIN; como OPERADOR | Abre Usuarios; en OPERADOR no hace nada | Sí (enlaces por rol) | | | | | Dante |
| T07 | Alt+/ o ? (fuera de un campo) | Abre la ayuda con el foco dentro | Parcial (teclas) | | | | | Dante |
| T08 | Esc con la ayuda abierta | Cierra y el foco vuelve a donde estaba | No | | | | | Dante |
| T09 | AltGr+2 (@) escribiendo en un campo | Escribe @, no navega | Sí (teclas) | | | | | Dante |
