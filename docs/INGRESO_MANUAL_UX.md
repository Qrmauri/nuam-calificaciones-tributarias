# Ingreso manual: tabla, vista previa y validaciones del cliente

Mejoras de ingreso manual para `main`, desarrolladas en `feature/ux-ingreso-manual`.
La publicación incorpora también la revisión de roles y navegación de `fe146c2`.
Se conservan el título de modificación, el corredor de la cabecera y las etiquetas
legibles de la revisión. El nuevo script reemplaza la conexión del botón de ceros
del script anterior para evitar dos manejadores sobre el mismo formulario.

## Reconocimiento y alcance

Django 5.2, HTML/CSS nuam y JavaScript vanilla. La vista y el formulario de negocio
siguen en calificaciones/views.py y forms.py. Backend: Decimal, base F8–F19,
ROUND_HALF_UP a ocho decimales, factores entre 0 y 1 y suma F8–F19 <= 1.
Los cambios de interfaz no modifican formularios de negocio, servicios, permisos,
URLs, modelos ni migraciones. La integración conserva los cambios de negocio
que el grupo ya había incorporado en `main`.
El nuevo templatetag modifica únicamente widgets de presentación.

Los conceptos de catalogo/factores.py respaldan F20–F28 Desde 2017 y F29–F33 Hasta 2016.
Las etiquetas de cada campo se imprimen sin renombrarlas. F34–F37 no tienen inputs.

## Archivos y cambios

| Archivo | Cambio |
| --- | --- |
| calificaciones/templates/calificaciones/nuevo.html | Selector activo, checkboxes juntos, tabla por tres grupos, base, contadores, resumen y barra sticky. |
| calificaciones/templates/calificaciones/_manual_field.html | Etiquetas, ayudas individuales y errores accesibles. |
| calificaciones/templates/calificaciones/_manual_table_row.html | Código, concepto íntegro, monto/valor y vista previa; mismo nombre e ID de input. |
| calificaciones/templatetags/manual_ui.py | TextInput decimal y año con guía de cuatro dígitos; aria-describedby/aria-invalid. No modifica validadores. |
| static/css/ingreso-manual.css | Tabla de escritorio y filas apiladas en móvil, foco, errores y barra de acciones. |
| static/js/manual-decimal.js | Normalización y aritmética exacta con BigInt; ocho decimales HALF_UP para vista previa. |
| static/js/ingreso-manual.js | Validación blur/submit, resumen enlazado, confirmación de salida, completar ceros y deshacer. |
| tests/manual-decimal.test.cjs | Cinco pruebas con node:test, sin dependencias nuevas. |
| tests/test_ingreso_manual.py | Campos únicos, modos, errores, opcionales y comparación de nombres/IDs/valores enviados. |
| oracle_tests/test_calificaciones.py | Ajuste de la expectativa del texto del botón a Calcular y revisar. |
| docs/INGRESO_MANUAL_UX.md | Esta evidencia y límites. |

Los bloques de carga de CSS/JS del layout base se agregaron en el incremento anterior.

## Comportamiento

- Montos: Código, Concepto, Monto y Factor (vista previa). Factores directos: Código,
  Concepto y Valor. Orden del teclado de arriba abajo, sin tabindex positivos.
- Monto/valor usan type=text e inputmode=decimal. No tienen flechas ni ajustes por rueda.
- Una coma sin punto se normaliza al salir o enviar. 1234,56 pasa a 1234.56;
  1,500 pasa a 1.500 y se rechaza por tres decimales. Mezclas como 1.234,56 se
  rechazan sin convertir. En directos se admiten hasta ocho decimales.
- La vista previa usa enteros escalados BigInt, no Number/float para importes.
  Base incompleta o monto inválido: guion. Base cero: factores con guion y error.
  Se comprueban límite de base y suma posterior al redondeo. El servidor recalcula
  y confirma siempre, incluidas reglas que no son numéricas.
- No se precargan ceros. Completar vacíos requiere confirmación; deshacer conserva
  los valores editados después. Solo afecta F8–F33.
- Se confirma antes de descartar cambios al cambiar de modo, cancelar o salir.
  Un formulario vacío cambia directamente. Cancelar no confirma calificaciones.
- Cada ayuda de dividendo/factor de actualización está debajo de su campo, vinculada
  por aria-describedby. Ambos checkboxes tienen el texto clickeable a la derecha.
- Errores del cliente o servidor: resumen con enlaces y foco en el primer problema;
  se conservan valores. Los opcionales se despliegan al enfocar un error interno.
- Sin JavaScript se conserva el envío al backend; no hay vista previa ni conversión
  de coma y se muestra una explicación. Se debe utilizar punto decimal.

## Verificación realizada

Integración con la revisión de roles de `main` comprobada el 12/12/2026:
140 pruebas sin SQL, 139 con Oracle/MongoDB y 8 pruebas Node aprobadas.
Se conservaron las pruebas de título de modificación y etiquetas de revisión;
la prueba del botón de ceros se adaptó a la nueva tabla y a su script único.
Los siguientes registros describen la verificación previa de la interfaz.

- 113 pruebas sin SQL aprobadas; 107 con Oracle/MongoDB reales aprobadas.
- 5 pruebas Node aprobadas: coma/precisión, ejemplo 368745318, HALF_UP en empate,
  enteros grandes, base cero/incompleta, suma excedida y completar solo vacíos.
- Contrato POST: mismo conjunto de nombres, IDs y valores para datos válidos en
  ambos modos. Comparación de widgets originales y nuevos en prueba automática;
  lectura del DOM antes/después confirmó también el contrato del formulario vacío.
  La normalización de coma es el cambio explícito de representación solicitado.
  El orden visual de campos puede cambiar el orden de pares del cuerpo HTTP;
  su contenido y significado son iguales. No se agregan campos calculados al POST.
- Navegador real: envío válido a revisión en ambos modos, regreso a editar, error
  de base cero, mezcla de separadores, ABC, exceso de decimales, foco al primer
  error, coma válida, ceros/deshacer y confirmación de cambio de modo con datos.
  Cambio sin datos: directo y sin diálogo. No se pulsó Confirmar y guardar.
- Vista a 320/768/1024/1440 px sin desborde horizontal del documento, con etiquetas
  asociadas a todos los inputs. Capturas de escritorio y móvil.
- Colores principales del sistema comprobados por luminancia sRGB: texto 14.50:1,
  ayudas 6.93:1, enlaces 5.50:1, errores 7.90:1, botón 14.98:1 y foco 4.65:1.
  Esto verifica esos pares; no equivale a una certificación completa WCAG.
- No existe linter configurado en el repositorio. Se ejecutaron node --check,
  compilación de Python, git diff --check y escaneo de secretos; no se instaló otro.

## Reproducir

```powershell
node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs
node --check static/js/ingreso-manual.js
node --check static/js/manual-decimal.js
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 test
```

Suite sin SQL desde Docker, con archivos privados locales:

```powershell
docker compose --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml --profile oracle-local exec -T web python manage.py test tests --settings=tests.settings --noinput
```

## Límites y decisiones

Corrección visual posterior: la ayuda de Ejercicio hacía que `margin-top:auto`
desplazara Mercado e Instrumento hacia abajo. En la identificación se alinean los
campos al inicio, se elimina ese margen y se unifica la altura a 44 px. Se comprobó
la misma coordenada superior de la primera fila en ambos modos y adaptación sin
desborde a 320/768/1024/1440 px. Solo cambió CSS; no se repitieron las suites de
backend porque no cambió el comportamiento. Captura: ingreso-identificacion-alineada.jpg.

- No se agregó pegado múltiple desde Excel: era opcional; se conserva el pegado
  normal de cada campo para evitar sobreescribir valores vecinos sin revisión.
- La prueba manual se hizo en el entorno local, no en QA de Dante.
- No se modificaron las reglas provisionales ni se certificó su aprobación tributaria.
- Las capturas muestran información ficticia. No contienen contraseñas ni sesiones.


## Correcciones de revisión antes de publicar

El factor de actualización opcional se comprueba también en el cliente con el límite
existente del servidor: 10 enteros y 8 decimales. Modificar un monto invalida los
mensajes previos del servidor sobre factores y vuelve a comprobarlos con la nueva
base. Al corregir un campo se retira su entrada del resumen de errores del servidor.
Los errores generales del servidor se mantienen para la siguiente revisión.

Dos pruebas Node ejecutan los eventos del script real con un DOM mínimo para
comprobar errores cruzados, resumen y actualización. No sustituyen el recorrido
visual en navegador. Una prueba adicional Django verifica que los ceros iniciales
no aumentan la precisión del coeficiente Decimal; esa observación de revisión no
requería cambiar el parser. El comportamiento se conserva en ambos modos.
