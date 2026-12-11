# Resultados de pruebas de la versión unificada 0.6.0

Fecha de revisión: 11 de diciembre de 2026. Código de la rama de integración
destinada a main. Las evidencias de versiones anteriores corresponden a sus propios
esquemas e implementaciones; no se suman a estos totales.

## Ejecución automática

| Suite | Ambiente | Resultado |
| --- | --- | --- |
| `tests` | Python 3.14.7 y dependencias fijadas en Docker; SimpleTestCase, sin SQL | 109 pruebas aprobadas. |
| `oracle_tests` | Oracle Free 23.26.4 y MongoDB 8.0.38 reales; esquema Oracle temporal y documentos Mongo identificados | 107 pruebas aprobadas. |

Se incluyen cálculo Decimal y el ejemplo del informe; formularios, sesiones,
firmas y contexto; usuarios/roles/corredores; CSV de montos/factores; MERGE,
totales y logs por fila; conflictos de versión y reanudación tras fallo de informe.

## Comprobaciones relevantes de la unificación

- Modificación, anulación e historial respetan el corredor de sesión. ADMIN debe
  seleccionarlo; OPERADOR no puede modificar/anular manualmente.
- Las correcciones de una fuente Bolsa crean una versión local. Anularla conserva
  el historial y vuelve a mostrar la fuente intacta. Otro corredor conserva su alcance.
- Dos conexiones que revisaron la misma versión solo permiten un cambio. Dos
  correcciones concurrentes de Bolsa crean una sola versión local y un solo log.
- Una FK diferida del log que falla al COMMIT revierte la modificación manual.
  Los casos CSV comprueban el rollback de esa fila sin perder otras confirmadas.
- Los triggers están compilados y los rechazos se identifican por ORA-20001 para
  auditoría y ORA-20002 para fuente/factores de Bolsa; no se acepta un trigger inválido
  como evidencia de protección.
- Los factores ajustados conservan montos/base, precisión y suma válida. Se marcan
  y auditan; el descarte al recalcular exige confirmación. F34–F37 siguen bloqueados.
- Las ediciones del catálogo cambian solo conceptos y son auditadas con versión.
  Un fallo del log revierte la edición; otros roles no gestionan el catálogo.
- El bloqueo de ingreso se mantiene en Oracle, invalida sesiones al bloquear y
  conserva mensajes genéricos. El restablecimiento de contraseña también desbloquea.
- El guardado de modelos/migraciones coincide y el esquema alternativo se rechaza
  antes de migrar. La configuración Compose no publica puertos de bases.

## Actualización local y navegador

Se creó un respaldo JSON privado y se verificó conservación de las filas anteriores
por comparación de contenido: 6 usuarios, 3 corredores, 7 calificaciones, 182 factores,
6 cargas y 21 logs. No se cambiaron las contraseñas originales. Migraciones locales
aplicadas, sin cambios de modelo pendientes; conexiones Oracle/MongoDB disponibles.

El navegador real comprobó las operaciones manuales, fuentes Bolsa, ajuste y
recálculo, catálogo, filtros e historial; la gestión de ADMIN y las cargas de ambos
formatos incluyeron creación, actualización, rechazos, conflicto y repetición.
Revisión en 320/768/1024/1440 px y comprobación del CSS servido por WhiteNoise.
Las demostraciones son ficticias; las cuentas de prueba de gestión quedan desactivadas.
Las dos suites completas y los tres flujos de navegador se repitieron después de
incorporar el diseño del compañero desde main `4d7fe23`, con los mismos resultados.

## Reproducción

```powershell
.\scripts\oracle_local.ps1 test
python manage.py test tests --settings=tests.settings --noinput
python scripts/check_compose.py --oracle-local
```

Python nativo requiere las dependencias instaladas. Las mismas pruebas sin SQL se
ejecutaron en la imagen Docker para usar exactamente sus versiones. El runner de
integración crea/elimina su esquema temporal y limpia solo los documentos de prueba;
no utiliza SQLite ni sustituye las bases de aplicación.

## Pendientes

Validación de reglas y homologación por nuam, F34–F37, sincronización real de Bolsa,
estrés/carga sostenida, corte real de red durante COMMIT, ensayo de restauración,
retención y producción/HTTPS. Los fallos inyectados de MongoDB se distinguen de la
FK real que falla al COMMIT. Estas comprobaciones no certifican producción.
