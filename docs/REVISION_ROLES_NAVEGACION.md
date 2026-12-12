# Revisión de roles, navegación, pantallas y permisos

Fecha: 11/12/2026. Commit revisado: `a87a77d`. Estado: análisis terminado. Describe el commit revisado, antes de los cambios decididos al final.

## Cómo se revisó

- Lectura del código y de los documentos del repo, y recorrido de la app con las cinco cuentas de demostración.
- La demo no tenía calificaciones ni cargas. Los flujos con datos se probaron en copias temporales con SQLite y dobles de MongoDB y de las sentencias propias de Oracle. **Eso no reemplaza una prueba con Oracle real.**
- Las 109 pruebas sin base pasan. Las 107 con Oracle y MongoDB no se repitieron en esta revisión.

## Conclusión

- Los permisos se comprueban en el servidor, en todas las rutas probadas. No se encontró ninguno que dependa solo de ocultar un botón.
- No se encontró forma de ver ni cambiar datos de otro corredor. Un registro ajeno responde el mismo 404 que uno inexistente.
- Ningún rol ve en el menú una opción que después le niegue el acceso.
- Las pantallas necesarias existen. Lo que falta son retoques, una regla por decidir (CSV sobre anuladas) y actualizar informe y presentación, que describen una versión anterior.

## Matriz de permisos

«Con corredor» significa que ADMIN eligió uno en Administración. «Propuesta» es la recomendación de la revisión; la matriz definitiva la valida nuam.

| Acción | OPERADOR | REVISION | ADMIN sin corredor | ADMIN con corredor | Propuesta |
| --- | --- | --- | --- | --- | --- |
| Ver calificaciones, historial y cargas | Sí | Sí | No | Sí | Igual |
| Crear (ingreso manual) | Sí | No | No | Sí | Igual para el 15/12; después, evaluar quitarlo a ADMIN |
| Modificar | No | Sí | No | Sí | Igual para el 15/12; después, evaluar quitarlo a ADMIN |
| Anular (solo versión local) | No | Sí | No | Sí | Igual para el 15/12; después, evaluar quitarlo a ADMIN |
| Cargar CSV (crea y actualiza) | Sí | No | No | Sí | Igual para el 15/12; después, evaluar quitarlo a ADMIN |
| Reactivar una anulada por CSV | **Sí, sin aviso** | No | No | Sí, sin aviso | Rechazar al OPERADOR; avisar a ADMIN |
| Confirmar o cancelar una carga | Solo las propias | No | No | Las de cualquier autor | Después: registrar quién cancela |
| Revisar o aprobar | No existe | No existe | No existe | No existe | No agregar; no está en las historias |
| Ver auditoría | No | Su corredor | Global | Global | Igual |
| Catálogo, cuentas y corredores | No | No | Sí | Sí | Igual |

Lo que dicen los documentos:

- `README.md`, `ADMINISTRACION.md` e `INTEGRACION.md` coinciden con el código.
- El informe y la presentación dicen que ADMIN es «solo lectura» y «solo ve el registro». No coincide con el código.
- `FASE_2.md`, `FASE_4.md` y `FASE_5.md` también dicen «solo auditoría», pero se declaran registros históricos.
- Que un CSV reactive una calificación anulada no está documentado.

Origen en el código: `cuentas/access.py:31-40`.

## Hallazgos que requieren cambios

### Gravedad alta

| ID | Hallazgo | Evidencia |
| --- | --- | --- |
| ROL-1 | Informe y presentación describen un ADMIN de solo lectura | `cuentas/access.py:36-39` |
| ROL-3, SEG-3 | Se afirma que los accesos denegados quedan en el log `nuam.seguridad`, pero nada escribe en él | `config/settings.py:119` |
| NAV-1, PAN-1, SEG-4 | La demo está vacía: no se puede mostrar la consulta, la modificación ni el aislamiento | `/calificaciones/` y `/cargas/` con los 4 usuarios de corredor |
| NAV-2, PAN-5 | Los errores 403 y 404 salen en inglés, sin menú ni salida | No existen `403.html` ni `404.html` |
| PAN-2, PAN-3, NAV-4, ROL-6 | Informe, láminas, capturas, guías y CSV de prueba corresponden a la versión anterior; los 5 CSV son rechazados | `cargas/csv_format.py:22-26` |
| PAN-4 | El ingreso por factores obliga a escribir 26 valores, casi todos 0 | `calificaciones/forms.py:43-51` |
| PAN-6 | Los rechazos del CSV muestran `__all__` como nombre de campo | `cargas/csv_format.py:69-71` |
| SEG-2 | Cinco claves malas bloquean la cuenta y cierran sus sesiones; con un solo ADMIN, nadie puede desbloquearla antes de 15 minutos | `cuentas/bloqueo.py:34-38` |
| NAV-3, PAN-11 | Una calificación anulada queda sin enlace a su historial, y «Ver calificación» en su carga da 404 | `calificaciones/selectors.py:11-18`, `cargas/templates/cargas/detalle.html:20` |

### Gravedad media

| ID | Hallazgo | Evidencia |
| --- | --- | --- |
| ROL-2, SEG-5 | Un CSV del OPERADOR reactiva lo que REVISION anuló; la vista previa dice solo «ACTUALIZAR» | `cargas/validation.py:41-43`, `cargas/oracle.py:51` |
| PAN-7 | OPERADOR y REVISION no ven en qué corredor trabajan | `cuentas/templates/cuentas/base.html:34-42` |
| PAN-8, NAV-7 | Tras ingresar aparece una ficha con nombres internos y un enlace a JSON | `cuentas/templates/cuentas/cuenta.html:12-13` |
| NAV-5 | Si la sesión vence al confirmar, el usuario reingresa y cae en un 405 en blanco | `cuentas/views.py` |
| PAN-9 | El historial muestra JSON; la auditoría de una anulación no muestra el cambio de estado | `calificaciones/change_views.py:126-128` |
| PAN-10 | Al confirmar una modificación no se ven los valores anteriores | `previa_cambio.html:4-9` |
| PAN-12 | La revisión previa muestra `False`, `ACC` y `FACTORES` | `previa.html:9-10` |
| PAN-13 | En 1366×768 los filtros dejan visible una sola fila | `static/css/integracion.css` |
| SEG-6 | Un formulario que ADMIN abre en un corredor se guarda en otro si cambia de corredor en otra pestaña | `calificaciones/views.py:93-95`, `cargas/views.py:78-83` |
| SEG-7, ROL-7 | Cancelar una carga no deja registro de quién la canceló | `cargas/validation.py:83-91` |
| ROL-4 | La cuenta ADMIN se llama `auditor` | `crear_usuarios_demo.py:18` |
| ROL-5 | REVISION corrige y anula, no aprueba: hay que saber explicarlo | `calificaciones/models.py:11-13` |
| NAV-6 | Al volver de un detalle se pierden filtros y página | Plantillas de detalle |

### Gravedad baja

Rol ausente en la auditoría (ROL-8), huecos en las pruebas de permisos (ROL-9), menú sin marcar en el catálogo y los alias (NAV-10), destinos de «Volver» y selección de corredor (NAV-8, NAV-9, NAV-11), datos en la pantalla de anular y mensajes de lista vacía (PAN-14, PAN-15), tareas de ADMIN (PAN-16), textos técnicos, accesibilidad y nombres de origen (PAN-17 a PAN-19), cambio de corredor simultáneo con una carga (SEG-8), cookies `Secure` (SEG-9) y límite de la inmutabilidad frente al dueño del esquema (SEG-10).

## Decisiones (11/12/2026)

Tomadas por Dante; falta comentarlas con el grupo. Las reglas de negocio siguen siendo provisionales hasta que nuam las valide.

| Tema | Decisión |
| --- | --- |
| ADMIN y las calificaciones | Conserva sus permisos, siempre dentro de un corredor elegido. Se corrigen informe y presentación. |
| CSV sobre una calificación anulada | Al OPERADOR se le rechaza la fila e indica que fue anulada. ADMIN puede reactivarla, con aviso antes de confirmar. |
| Anulación por error | REVISION y ADMIN podrán reactivar la calificación; la acción queda en la auditoría. |
| Accesos denegados | No se registran. Se quita esa afirmación de informe, guion y preguntas. |
| Cuenta ADMIN de demostración | Pasa de `auditor` a `administrador`. |
| CSV de montos (HU08) | Se declara construido, con formato provisional. |

Pendientes: usar «Bolsa» o «Sistema» para el mismo origen, y si cada usuario podrá cambiar su propia clave.
