# Mantenedor de Calificaciones Tributarias — nuam

Proyecto Integrado, Analista Programador, INACAP. La versión **0.7.0** reúne el
avance de las fases 1–5, el administrador completo y las funciones de modificación,
anulación e historial. `main` es la línea compartida del proyecto unificado.

Referencia funcional: [prototipo del grupo](https://giant-weta-skjd52.my.canva.site/).
Las fórmulas, la homologación tributaria y el formato CSV siguen siendo propuestas
de desarrollo pendientes de validar con nuam.

La versión 0.7.0 incorpora el código de acceso por correo del PR #17: obligatorio para
ADMIN y opcional para OPERADOR/REVISION. Antes de desplegar, preparar SMTP y el
correo de los ADMIN existentes; ver [configuración y pruebas OTP](docs/AUTENTICACION_OTP.md).
No sustituye el modelo de usuario ni cambia el ingreso por nombre de usuario.

El proyecto incorpora [Google Authenticator (TOTP)](docs/AUTENTICADOR_TOTP.md): cada
cuenta puede activar el teléfono como segundo paso en lugar del correo. Las
cuentas no configuradas conservan su método actual. Requiere preparar una clave
privada por instalación y la migración incremental `cuentas.0005`. Mauricio
autorizó integrarlo a `main` mediante el PR #21 para compartirlo con el grupo;
la revisión posterior y la prueba del autenticador con un teléfono real siguen
pendientes. No incluye credenciales ni claves de la demo.

Al actualizar con `scripts/oracle_local.ps1`, se conserva automáticamente el
montaje de `.secrets/totp/totp.key`. **Guardar esa clave original y los volúmenes**:
no regenerarla ni repetir el enrolamiento. Si falta una clave previamente usada,
el inicializador detiene la actualización. Consultar la
[guía para actualizar](COLABORACION.md#actualizar-una-instalación-existente).

**Estado del QA (22/12/2026):** el QA automatizado en el servidor de Dante aprobó
`main 58870f3` (84 comprobaciones; el bloqueo por cinco intentos quedó sin
ejecutar allí). Se hizo con guiones y emulación. Siguen pendientes la prueba del
autenticador con un teléfono real, la entrega por Gmail, una tablet y un teléfono
físicos y la etiqueta final. Ver el [procedimiento para Dante](docs/DESPLIEGUE_QA_V070.md).
La [nota para Eval 4](docs/NOTA_EVAL4_V070.md) distingue lo probado de los pendientes.

Para trabajar con compañeros que usan distintas IA, seguir
[la guía compartida](COLABORACION.md#usar-distintas-ia). Las reglas están en
[AGENTS.md](AGENTS.md) y el avance/pendientes en
[CONTEXTO_COMPARTIDO.md](docs/CONTEXTO_COMPARTIDO.md).

## Qué incluye

- Ingreso manual por montos o factores, revisión y confirmación firmada.
- Ajuste explícito de factores calculados, conservando montos/base y registrando
  los valores finales. El recálculo pide confirmar el descarte de ajustes previos.
- Consulta con filtros, modificación, anulación lógica, reactivación e historial por llave.
- Fuentes ficticias de Bolsa de solo lectura: una versión local vigente prevalece
  para su corredor; anularla permite volver a ver la fuente original.
- CSV de **montos y factores**, validación, previsualización, rechazos y
  confirmación/reanudación. Oracle realiza MERGE por llave en una transacción por fila.
- ADMIN completo: cuentas, roles, activación, restablecimiento de contraseñas,
  corredores, conceptos del catálogo y auditoría global. Selección explícita de
  corredor antes de operar datos tributarios.
- Bloqueo de ingreso tras intentos fallidos, sesiones con vencimiento, CSRF,
  formularios firmados y control de versiones.
- Diseño visual nuam aportado por el grupo, con menú adaptable y administración
  integrada; sin la opción «Inicio» del menú anterior.
- Auditoría protegida por el ORM y triggers Oracle; protección de las fuentes Bolsa
  y sus factores. Ningún rol puede editar o borrar logs.

## Arquitectura

| Componente | Responsabilidad |
| --- | --- |
| Django | Monolito con apps `calificaciones`, `calculo`, `cargas`, `auditoria`, `cuentas` y `catalogo`. |
| Oracle | Única base del ORM y fuente de verdad: usuarios, sesiones, corredores, catálogo, calificaciones, factores, CARGA y auditoría. |
| MongoDB | Informes CSV con filas válidas/rechazadas, errores y resultados, mediante repositorio PyMongo directo y filtros por corredor. |
| Docker Compose | Entorno compartido con imágenes fijadas, volúmenes y red interna. Solo la web publica un puerto en loopback. |
| WhiteNoise | Sirve los estáticos recopilados al construir la imagen. |

Oracle puede ser externo o del perfil local Free. MongoDB no sustituye Oracle;
reemplaza el detalle previsto como CARGA_FILA/CARGA_ERROR. No se utiliza Djongo ni
django-mongodb-backend. No existe una transacción distribuida entre las dos bases.

## Permisos vigentes

| Función | OPERADOR | REVISION | ADMIN |
| --- | --- | --- | --- |
| Consulta e historial | Su corredor y fuente Bolsa disponible | Su corredor y fuente Bolsa disponible | Corredor seleccionado |
| Ingreso manual | Su corredor | No | Corredor seleccionado |
| Modificación y anulación local | No | Su corredor | Corredor seleccionado |
| Reactivar una anulada desde el historial | No | Su corredor | Corredor seleccionado |
| Subida CSV de montos/factores | Su corredor | No | Corredor seleccionado |
| Reactivar una anulada por CSV | No; la fila se rechaza | No | Corredor seleccionado, con aviso |
| Confirmar/cancelar cargas | Propias de su corredor | No | Cualquier autor del corredor seleccionado |
| Consultar informes CSV | Su corredor | Su corredor | Corredor seleccionado |
| Auditoría | No, salvo historial del registro | Su corredor | Global, incluso con corredor activo |
| Usuarios, roles, corredores y conceptos | No | No | Gestión global auditada |

El corredor operativo siempre se obtiene de la sesión. El selector validado de
ADMIN es el único formulario que establece ese contexto; los campos de un CSV o
formulario tributario no pueden reemplazarlo. La fuente Bolsa es global de lectura;
las correcciones son locales y no exponen datos de otros corredores.

ADMIN debe elegir un corredor antes de operar porque toda calificación pertenece a
uno: así se evita trabajar en la empresa equivocada y el cambio de corredor queda auditado.

Una calificación anulada no vuelve a quedar vigente sin que se note. Si el CSV de un
OPERADOR la incluye, la fila se rechaza e indica que fue anulada. ADMIN sí puede
reactivarla por CSV, con un aviso antes de confirmar. Si se anuló por error, REVISION
o ADMIN la reactivan desde su historial, y la acción queda en la auditoría.

ADMIN no puede desactivarse ni quitarse su propio rol. Cambiar acceso o contraseña
invalida sesiones anteriores; `is_staff`/`is_superuser` no sustituyen el rol de negocio.
Editar un concepto del catálogo no cambia fórmulas ni factores habilitados.

## Reglas y consistencia

- `Decimal`, factores con ocho decimales y redondeo provisional `ROUND_HALF_UP`.
- F8–F33 requieren valores explícitos; F34–F37 permanecen vacíos y bloqueados.
- La suma F8–F19 no puede superar 1, incluidos excesos por redondeo.
- Llave: corredor, ejercicio, mercado, instrumento, fecha de pago y secuencia.
  El alta manual genera una secuencia Oracle mayor que 10.000; CSV y correcciones
  de registros existentes conservan la secuencia correspondiente a su llave.
- Cada cambio tributario y su log se confirman juntos en Oracle. En CSV, también
  los factores y totales de esa fila comparten transacción; un fallo del log revierte la fila.
- La versión revisada se comprueba al modificar, anular y confirmar CSV.
  Las confirmaciones repetidas se reconocen sin duplicar el cambio ni su log.
- CARGA conserva cabecera, hashes y totales; MongoDB guarda el informe. Si falla
  el informe después de un commit Oracle, la carga se puede reanudar desde sus logs.
- CSV de desarrollo: UTF-8, separador `;`, punto decimal, fecha DD-MM-AAAA,
  encabezados fijos descargables; máximo 1 MiB y 500 filas. Las plantillas de la
  implementación anterior de main tienen otro contrato y deben descargarse nuevamente.

El ejemplo del informe con base `368745318` está cubierto por las pruebas del
cálculo y del formulario. Su aprobación tributaria sigue pendiente de nuam.

## Inicio con Oracle Free local

Requisitos: Docker Desktop con contenedores Linux, Docker Compose y Python 3.14
para generar los archivos locales. Ejecutar desde la carpeta del repositorio:

```powershell
python scripts/init_env.py
python scripts/init_oracle_env.py
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 seed
.\scripts\oracle_local.ps1 check
```

Los generadores crean secretos propios y se niegan a sobrescribir archivos
existentes. `seed` guarda las credenciales de demostración en el archivo privado
`.secrets/usuarios-desarrollo.json`; no las imprime. La cuenta
`administrador` es ADMIN completo. Cada integrante genera sus propias claves; no
compartir `.env` ni `.secrets`.

La web usa `http://127.0.0.1:8000/cuenta/ingresar/` por defecto. El puerto depende
de `WEB_PORT`; en el equipo de desarrollo original se utiliza **18000**.
Si se cambia, ajustar también los orígenes CSRF. Oracle y MongoDB no publican puertos.

Para Oracle externo y los detalles del perfil local, consultar
[ORACLE_LOCAL.md](ORACLE_LOCAL.md). La aplicación se conecta con su usuario de
esquema; SYS/SYSTEM se reserva al aprovisionamiento y al runner temporal de pruebas.

### Actualizar una instalación existente de las fases

Conservar `.env`, `.env.oracle.local`, `.secrets` y los volúmenes. Obtener `main`
y ejecutar `up`, `migrate` y `check`; **no repetir seed ni regenerar contraseñas**.
Si la base tiene la cuenta `auditor`, su nombre anterior, cambiarlo a `administrador`
en **Administración → Usuarios**; la contraseña no cambia.
Las migraciones agregan campos/tablas y reparan la compilación del trigger del log.
Se comprobaron sobre el Oracle local conservando todas las filas y contraseñas anteriores.

La versión alternativa de main `23097a3` tenía otro esquema. El proyecto bloquea
sus tablas antes de migrar; si alguien la hubiera instalado, necesitaría un plan
de traslado a un esquema separado. No usar `--fake` ni borrar volúmenes para resolverlo.
El grupo confirmó que esa versión solo estaba en GitHub.

## Rutas principales

| Ruta | Función |
| --- | --- |
| `/cuenta/ingresar/` | Ingreso; `/login/` se conserva como alias. |
| `/cuenta/administracion/` | ADMIN completo; `/admin/` dirige a este panel. |
| `/cuenta/administracion/corredor/` | Selección de contexto del administrador. |
| `/calificaciones/` | Consulta; detalle, modificación, anulación e historial desde cada registro. |
| `/calificaciones/nueva/` | Ingreso manual; `/calificaciones/ingresar/` se conserva como alias. |
| `/cargas/` | Cargas e informes; desde «Nueva carga» se elige montos o factores. |
| `/auditoria/` | Auditoría con filtros; `/log/` se conserva como alias. |
| `/catalogo/` | Conceptos provisionales administrados por ADMIN. |
| `/health/live/` | Salud web y versión; no certifica la conexión de las bases. |

La salud devuelve `status: ok`, `version: 0.7.0` y el marcador heredado `phase: 5`.
La disponibilidad real de ambas bases se comprueba con `check_connections`, no con ese marcador.

## Pruebas

```powershell
.\scripts\oracle_local.ps1 test
python manage.py test tests --settings=tests.settings --noinput
python scripts/check_compose.py --oracle-local
```

El comando Python requiere instalar `requirements.txt` en ese intérprete. Las
pruebas `tests` son `SimpleTestCase` y no ejecutan SQL. `oracle_tests` crea un
esquema Oracle temporal y usa MongoDB real, limpiando solo sus documentos de prueba.
No se utiliza SQLite. El runner de integración es el único que recibe la cuenta
administrativa necesaria para crear y eliminar su esquema temporal.

Verificación de la integración de roles y mejoras del ingreso manual (12/12/2026):
**140 pruebas sin SQL, 139 con Oracle/MongoDB reales y 8 pruebas JavaScript**.
La evidencia histórica y los límites están en
[docs/RESULTADOS_PRUEBAS.md](docs/RESULTADOS_PRUEBAS.md).
Las mejoras de interfaz y su recorrido en navegador están en
[docs/INGRESO_MANUAL_UX.md](docs/INGRESO_MANUAL_UX.md).

Para actualizar una instalación local ya configurada, guarda primero tus cambios y ejecuta:

```powershell
git switch main
git pull --ff-only
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 check
```

Conserva los archivos `.env`, `.env.oracle.local` y los volúmenes existentes.
La migración de auditoría de la revisión de roles también debe aplicarse al actualizar.
No es necesario volver a crear usuarios ni regenerar contraseñas.

## Autoría y uso de IA

Proyecto desarrollado por el Grupo 2, Sección 2 de Proyecto Integrado (INACAP):
Mauricio, Dante y Montserrat. El equipo es responsable del diseño, el código,
las decisiones y la entrega.

El grupo usó asistentes de IA como apoyo, entre ellos OpenAI Codex, Claude
(Anthropic) mediante Claude Code y GitHub Copilot, para implementar y revisar
código, preparar pruebas, redactar documentación y proponer cambios.

Mauricio trabajó con OpenAI Codex en implementación, pruebas y documentación;
un ejemplo es la propuesta de autenticación OTP del
[PR #17](https://github.com/Qrmauri/nuam-calificaciones-tributarias/pull/17).
Este reconocimiento complementa los aportes de Dante y Montserrat y el uso de
Claude y Copilot ya documentado; no modifica sus créditos ni la autoría de commits.

Cada pull request debe indicar la herramienta utilizada, el alcance de su ayuda,
las verificaciones y los pendientes. Una propuesta publicada no implica que ya
esté revisada, integrada en `main` o probada en QA; su estado se consulta en el PR.
La línea `Co-Authored-By` puede complementar ese registro cuando corresponda,
pero su ausencia en un commit histórico no demuestra que no se usó IA.
Ver [COLABORACION.md](COLABORACION.md#reconocer-el-aporte-de-una-ia).

## Documentación y trabajo del grupo

- [INTEGRACION.md](INTEGRACION.md): decisiones de unificación, conservación y actualización.
- [ADMINISTRACION.md](ADMINISTRACION.md): cuentas, contexto y permisos.
- [FASE_3.md](FASE_3.md), [FASE_4.md](FASE_4.md) y [FASE_5.md](FASE_5.md): registros históricos y reglas provisionales.
- [COLABORACION.md](COLABORACION.md): trabajo compartido sobre main y ramas de tareas.

Pendientes: validación de nuam, conexión real con Bolsa, F34–F37, políticas de
retención, respaldos/restauración, cargas mayores, HTTPS y despliegue de producción.
Las fuentes de Bolsa incluidas son ficticias, no una sincronización externa.
Esta entrega mantiene la protección de datos y los acuerdos de desarrollo; no es
una certificación tributaria ni de producción.
