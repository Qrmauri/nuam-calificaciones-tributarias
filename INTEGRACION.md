# Unificación de nuam, versión 0.6.0

## Decisión autorizada

Mauricio solicitó unificar las dos versiones y dejar main con Oracle, ADMIN
completo y CSV de montos/factores. Confirmó que el main alternativo solo se había
subido a GitHub y no tenía una base con datos que trasladar.

Se conservaron las migraciones y el esquema Oracle probado de
`feature/administrador-completo` (`5e70cee`). La integración conserva como padres
Git ese desarrollo y `main` (`23097a3`), y adapta las funciones nuevas a un modelo
común. Los cambios se guardaron en incrementos comprobados; no se mezclaron dos
esquemas ni se borraron datos.

Antes de publicar se incorporó también el main actualizado `4d7fe23`: diseño nuam,
fuente DM Sans y menú sin «Inicio» del compañero. La estructura visual se adaptó
a las rutas, formularios y controles de acceso del sistema unificado, incluida
Administración. Los templates del esquema alternativo no se sirven en paralelo.
Los casos del archivo suelto `test_calculo.py` se conservan cubiertos en
`tests/test_calculo.py` y `tests/test_ingreso_manual.py`, con la API Decimal vigente
y el ejemplo del informe; no se mantiene una importación de servicios retirados.

## Funciones reunidas

| Área | Resultado |
| --- | --- |
| Oracle y MongoDB | Oracle sigue siendo la fuente de verdad. MongoDB conserva informes CSV mediante PyMongo con filtro de corredor. |
| ADMIN | Gestión de cuentas, roles, corredores, contraseñas, conceptos y auditoría global. Operación tributaria por contexto de sesión seleccionado. |
| CSV | Montos/factores, plantillas estrictas, MERGE Oracle, versión esperada, log y totales por fila y reanudación. |
| Manual | Montos/factores, revisión firmada y ajustes explícitos de factores sin perder montos/base. |
| Correcciones | REVISION y ADMIN modifican/anulan con versión revisada, confirmación firmada y log en la misma transacción. |
| Bolsa | Fuentes ficticias globales de solo lectura; las correcciones crean versiones locales. Anular la versión local restituye visibilidad de la fuente. |
| Historial | Operaciones de una llave dentro del corredor de sesión, incluidas las versiones anuladas. |
| Catálogo | ADMIN puede editar conceptos provisionales con control de versión y auditoría. No puede cambiar reglas ni habilitar F34–F37. |
| Seguridad | Bloqueo de ingreso, invalidación de sesiones, protección del log y de Bolsa con triggers Oracle, CSRF y firmas. |
| Interfaz | Filtros de origen y auditoría, rutas de compatibilidad y estáticos servidos por WhiteNoise. |

El esquema usa nombres y modelos de las fases verificadas. Los modelos duplicados
de la otra implementación se conciliaron con esas responsabilidades; su historial
permanece en Git. No se mantiene una segunda aplicación ni una suite SQLite.

## Reglas que prevalecen

Se mantienen los acuerdos aprobados: corredor desde sesión; ADMIN completo;
F8–F33 explícitos y F34–F37 bloqueados; Decimal y ocho decimales; rechazo de suma
F8–F19 mayor que 1; CSV de desarrollo UTF-8, `;`, punto decimal, DD-MM-AAAA,
1 MiB/500 filas y encabezados descargables.

Las plantillas del main alternativo tenían otro contrato. Deben descargarse
nuevamente desde la versión unificada. Las correcciones conservan la llave del
pago, incluida la secuencia; el alta manual nueva sigue usando la secuencia Oracle
mayor que 10.000. Los ajustes de factores son explícitos y auditados; descartarlos
al recalcular requiere confirmación.

Las fuentes de Bolsa se crean exclusivamente para demostración mediante:

```powershell
docker compose --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml --profile oracle-local exec web python manage.py crear_bolsa_demo --actor administrador --confirmar
```

En una base anterior donde la cuenta ADMIN aún se llama `auditor`, usar ese nombre en
`--actor` o renombrarla antes en **Administración → Usuarios**.

El comando crea SIM-A, SIM-B y SIM-C con un log global por fuente, sin cambiar
fuentes ya creadas. No importa datos reales ni sincroniza con Bolsa. No crea ni
restablece cuentas o contraseñas.

## Actualización de la base existente

Antes del despliegue local se creó un respaldo JSON privado con la imagen
anterior. Se guardó bajo `.secrets/backups`, fuera de Git y del contexto Docker.
No compartirlo: contiene datos y hashes de autenticación.

Se compararon los valores de todas las columnas anteriores antes/después de las
migraciones en seis tablas: **6 usuarios, 3 corredores, 7 calificaciones,
182 factores, 6 cargas y 21 logs**. Cantidades y huellas del contenido coincidieron;
las cuentas y contraseñas anteriores se conservaron. Las demostraciones posteriores
agregan filas ficticias y sus logs, sin alterar esa evidencia de conservación.

Migraciones principales: nuevos campos de estado/origen y ajustes; recibo único de
cambios manuales; bloqueo de ingreso; catálogo de conceptos; restricciones de
auditoría ampliadas y triggers de fuentes Bolsa. La migración de reparación del
log compila su trigger correctamente con el backend Oracle. Se comprobó estado
VALID para los tres triggers y rechazo con ORA-20001/ORA-20002.

El esquema alternativo del main previo se detecta y bloquea antes de aplicar
migraciones. No hay un traslado automático de datos desde él porque el grupo
confirmó que no lo utilizó. Si apareciera una instalación de ese esquema, exige
un plan de exportación/traslado a una base separada, conservando la original.

## Comandos de actualización y prueba

En una copia existente y limpia del repositorio:

```powershell
git fetch origin
git switch main
git pull --ff-only
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 test
python manage.py test tests --settings=tests.settings --noinput
```

El comando Python necesita `requirements.txt` instalado. Conservar los secretos
locales y volúmenes. No repetir seed ni regenerar las claves al actualizar. La
autenticación puede exigir volver a iniciar sesión; la contraseña no cambia.

Las pruebas de integración usan un esquema temporal diferente del de aplicación.
No usar `down -v`, `--fake` ni invertir migraciones a ciegas sobre una base con
fuentes o eventos nuevos. Recuperar una versión anterior exige coordinar código
compatible y respaldo; no basta con volver a una rama con otro esquema.

## Verificación y límites

Se aprobaron 109 pruebas sin SQL y 107 de Oracle/MongoDB reales, con rollback real
al COMMIT, concurrencia en cargas y cambios manuales, aislamiento, roles, CSRF,
firmas, sesiones, catálogo y fuentes inmutables. El navegador comprobó los flujos
principales y ambos formatos CSV. Ver `docs/RESULTADOS_PRUEBAS.md`.

No se certificaron producción, restauración del respaldo, carga sostenida ni
sincronización real con Bolsa. El respaldo se verificó como JSON; la restauración
completa debe ensayarse en otro entorno. La validación tributaria y homologación
continúan pendientes de nuam.
