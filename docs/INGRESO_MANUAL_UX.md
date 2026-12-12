# Mejoras del ingreso manual

Rama de trabajo: `feature/ux-ingreso-manual`, basada en main `a87a77d`.

## Comportamiento

Simplificación posterior solicitada por el usuario: se retiran el indicador de pasos
y los accesos internos. Se muestran «Tengo montos / Tengo factores» y «Revisar datos».
Los datos opcionales se agrupan en «Más datos del pago»; se abren al mostrar errores
y al seguir un enlace hacia un campo oculto. Las fórmulas y pendientes se consultan
en «Ayuda para completar los valores». Los conceptos tributarios conservan su nombre.

- Modos montos/factores con selección visible. Cambiar de modo, cancelar o salir
  con entradas modificadas solicita confirmación; no convierte los valores.
- Secciones F8–F19 y F20–F33 con explicación del papel de la base, sin cambiar
  el cálculo. Dos columnas en escritorio y una en pantallas angostas.
- Identificación de campos obligatorios y opcionales; conceptos completos y
  alineación de entradas, con instrucciones breves.
- Resumen de errores del servidor con enlaces a los campos; conserva lo ingresado.
- Botón «Usar 0 en los campos vacíos» para completar únicamente factores vacíos, previa
  confirmación. Deshacer respeta los valores editados después. No completa F34–F37.
- F34–F37 se explican en un aviso compacto y continúan bloqueados en el servidor.
- Barra de acciones al desplazarse con «Revisar datos». La revisión firmada y la
  confirmación definitiva se conservan.
- Los scripts no calculan factores, no usan float ni guardan entradas en el
  navegador. Sin JavaScript se conserva el formulario y la validación del servidor;
  se advierte que cambiar de modo no conserva valores.

## Archivos

`calificaciones/templates/calificaciones/nuevo.html` y `_manual_field.html`;
`static/css/ingreso-manual.css`; `static/js/ingreso-manual.js`;
dos bloques de extensión en `cuentas/templates/cuentas/base.html`;
pruebas de presentación en `tests/test_ingreso_manual.py`.

No se modifican modelos, migraciones, servicios de cálculo, formularios de negocio,
permisos ni transacciones de guardado/auditoría.

## Verificación realizada

- 112 pruebas sin SQL aprobadas, incluidas comprobaciones de factores,
  errores enlazados, conservación de valores y disponibilidad de datos opcionales.
- 107 pruebas con Oracle/MongoDB reales aprobadas, con permisos, precisión,
  correcciones, confirmaciones y rollback de auditoría.
- Imagen Docker construida con collectstatic y aplicación local iniciada.
- Sintaxis JavaScript, diff y escaneo de secretos comprobados.

## Verificación de navegador pendiente

La página local exige iniciar sesión. Pendiente probar tras el acceso:
confirmar/cancelar salida, completar/deshacer ceros, enlaces/foco de errores,
montos y factores hasta la revisión y presentación en escritorio/móvil. La
autenticación requiere la cuenta existente, sin cambiar contraseñas ni permisos.

## Comandos

Desde el repositorio configurado:

```powershell
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 test
```

Suite sin SQL con dependencias de la imagen:

```powershell
docker compose --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml --profile oracle-local exec -T web python manage.py test tests --settings=tests.settings --noinput
```

Esta rama todavía no se ha publicado ni fusionado a main. La evidencia histórica
de main 0.6.0 en RESULTADOS_PRUEBAS.md conserva sus cifras originales 109/107.
