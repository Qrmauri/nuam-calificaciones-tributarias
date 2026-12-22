# Resultados de pruebas del proyecto

## Control de acceso unido a `main` — rama `feature/control-acceso`, 22/12/2026

Resultado final de la rama, con `main` `26547b9` (PR #25, #26 y #27) ya unido. Las tres
secciones siguientes son los pasos previos y conservan sus cifras.

| Control | Resultado |
| --- | --- |
| Suite `tests`, contenedor sin red | 256 aprobadas. |
| Suite completa `oracle_tests`, Oracle y MongoDB reales y temporales | 210 aprobadas, en dos grupos: 121 y 89. |
| `node --test` de los tres archivos JavaScript | 19 aprobadas. |
| `check_compose.py --oracle-local`, con y sin TOTP | Válido. |
| Quitar cada control por separado (20 variantes) | Las pruebas fallan en las 20. |
| Dos perfiles de Chrome y Firefox, por script | 63 de 63 comprobaciones. |
| Comparación byte a byte por HTTP real, sin sesión y con cookie inventada | 216 respuestas, sin diferencias. |
| Con hilos, a la vez: 12 ingresos, 240 páginas y 8 cargas CSV | Sin errores. |

Cambio de esta etapa: si el secreto del navegador es correcto y solo cambió el
User-Agent, la sesión se cierra y se vuelve al ingreso con `next`; antes daba 404.
La unión tuvo un solo conflicto, en `docs/CONTEXTO_COMPARTIDO.md`: se conservaron
ambas secciones.

Una revisión independiente, sobre `59d9f8a` y anterior al cambio del User-Agent, no encontró fallas graves. Quedan abiertos
sus hallazgos menores y los que ya estaban en `4f87330`; no se corrigieron aquí.

## 404 idéntico en vez de 403 — rama `feature/control-acceso`, 22/12/2026

Cambio de decisión posterior a la sección «Control de acceso» de más abajo: un acceso
sin sesión o con una cookie copiada responde como una dirección inexistente.

| Control | Resultado |
| --- | --- |
| Suite `tests`, contenedor sin red | 231 aprobadas. |
| Suite completa `oracle_tests`, Oracle y MongoDB reales y temporales | 202 aprobadas, en dos grupos: 98 y 104. |
| `node --test` de los tres archivos JavaScript | 18 aprobadas. |
| Quitar cada control por separado (17 variantes) | Las pruebas fallan en las 17. |
| Comparación byte a byte por HTTP real, sin sesión y con cookie inventada | 216 respuestas; una sola distinta por método y caso. |
| Dos perfiles de Chrome y Firefox, por script | 59 de 59 comprobaciones. |
| Varios usuarios a la vez, con hilos | Sin errores; ver la sección del error 500. |

La comparación excluye solo la fecha y, en la redirección, la propia dirección pedida.

## Error 500 tras 30 segundos sin uso — rama `feature/control-acceso`, 22/12/2026

El navegador puede abrir una conexión y dejarla sin usar. El trabajador `sync` de
gunicorn le dedicaba un proceso entero y a los 30 s la cortaba con un 500, que el
navegador podía mostrar en el clic siguiente. Se cambió a `gthread`, con 2 procesos
de 8 hilos, en el `CMD` del `Dockerfile`. Ningún archivo Compose redefine ese comando.

| Prueba, sin Oracle | `4f87330` | Con hilos |
| --- | --- | --- |
| Conexión abierta sin enviar datos | 500 a los 30 s | Se cierra a los 7 s, sin respuesta |
| Peor espera de otros usuarios con 12 conexiones ociosas | Más de 45 s; con solo 2 ociosas, 33 s | 0,01 s |
| 300 solicitudes, 30 a la vez | 300 correctas | 300 correctas |

Con 4 hilos, las 12 conexiones ociosas demoraban 4,7 s a otros usuarios; por eso son 8.

**Conexiones a Oracle.** Los hilos solos no bastaban: al abrir una conexión por
solicitud, Oracle rechazaba muchas (`ORA-12516`) con varios usuarios a la vez. Ahora
cada hilo reutiliza la suya y la comprueba antes de usarla (`CONN_MAX_AGE = 60`,
`CONN_HEALTH_CHECKS`). Son 16 como máximo; Oracle Free admite 200 procesos.

| Con Oracle y MongoDB reales y temporales, 240 páginas de 24 en 24 | Correctas | Tiempo |
| --- | --- | --- |
| `sync`, como en `4f87330` | 240 | 7,2 s |
| 8 hilos, una conexión por solicitud | 122 y 135, en dos pasadas | 3,6 s |
| 4 hilos, una conexión por solicitud | 106 y 133, en dos pasadas | 3,4 s |
| 8 hilos, conexión reutilizada | 240 | 2,1 s |

También a la vez: 12 ingresos, 8 cargas CSV y 5 claves incorrectas, que dejaron la
cuenta bloqueada. Tras cortar las 16 conexiones desde Oracle, las 240 páginas
siguientes respondieron bien.

El cliente de MongoDB se crea y cierra en cada uso, el código no guarda estado global
que cambie y el bloqueo de cuentas usa `select_for_update`. El contenedor sigue
siendo de solo lectura, con `/tmp`.

Límites: gunicorn ya no corta una solicitud que tarde más de 30 s, y 16 conexiones que
envíen un encabezado a medias pueden ocupar todos los hilos mientras sigan abiertas.
Un navegador no hace eso; en producción lo resuelve el proxy que también da HTTPS.

## Control de acceso — rama `feature/control-acceso`, 22/12/2026

Base `4f87330`. Sin migraciones, dependencias ni JavaScript nuevos.

| Control | Resultado |
| --- | --- |
| `python manage.py test tests --settings=tests.settings --noinput`, contenedor sin red | 228 aprobadas (207 anteriores y 21 nuevas). |
| Suite completa `oracle_tests`, Oracle y MongoDB reales en un proyecto Compose temporal | 200 aprobadas (181 anteriores y 19 nuevas): 96 en 148,8 s y 104 en 114,0 s. |
| `node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs tests/atajos.test.cjs` | 18 aprobadas. |
| `python scripts/check_compose.py --oracle-local` y con `--totp` | Ambos válidos. |
| Quitar cada control por separado (12 variantes) y repetir `tests.test_control_acceso` | Las pruebas fallan en las 12. |
| Guion en dos perfiles de Chrome 154 y Firefox 161, sin ventana | 54 comprobaciones aprobadas. |

La suite Oracle se ejecutó en dos grupos simultáneos, cada uno con su esquema y
tablespace temporales. En una primera ejecución falló una prueba nueva, que leía
el log desde el registro raíz; se corrigió la prueba y se repitió la suite completa.

Se adaptaron pruebas existentes por el cambio de comportamiento: sin cookie de
sesión ahora se espera 403 en vez de 302; la sesión invalidada muestra el texto
genérico; y las sesiones simuladas reciben la cookie del navegador
(`tests/navegador.py`). Los ingresos por formulario usan la cookie real.

Pendientes: QA de Dante, tablet física y HTTPS real. Ver [SEGURIDAD.md](SEGURIDAD.md#control-de-acceso).

## Actualización conservando Google Authenticator — 19/12/2026

Rama `codex/conservar-totp-al-actualizar`, base main `581e800`. Resultados de esta
sesión, separados de las ejecuciones históricas que siguen más abajo:

| Control | Resultado |
| --- | --- |
| `python manage.py test tests --settings=tests.settings --noinput` en imagen `nuam-actualizacion-totp:0.7.0`, sin red | 187 aprobadas en 3,270 s, sin SQL. Incluye mensajes de resultado incierto para modificación, anulación y reactivación. |
| Suite completa `oracle_tests` en la imagen candidata | 181 aprobadas en 122,638 s con Oracle/MongoDB reales. Esquema exclusivo `nuam_actualizacion_totp_temporal`, eliminado al terminar; sin migrar el esquema de trabajo. Incluye 21 pruebas TOTP y una prueba nueva con COMMIT real seguido de pérdida de respuesta simulada. |
| `node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs tests/atajos.test.cjs` | 14 aprobadas. |
| `./tests/oracle-local.test.ps1` | Nueve escenarios aprobados tanto con PowerShell 7 como con Windows PowerShell 5.1; Docker simulado, sin claves ni bases reales. Cubre las siete acciones del inicializador, clave ausente, persistencia tras `down`, fallos de inspección, ruta Docker Desktop y montaje desde otra ruta. |
| `python scripts/check_compose.py --oracle-local` y con `--totp` | Ambos válidos: redes, puertos, persistencia, imágenes y montaje del secreto. |
| Construcción Docker y `collectstatic`; `git diff --check` | Aprobados. |

La prueba de COMMIT confirma que el registro y su auditoría pueden estar guardados
aunque el cliente no reciba la respuesta. El mensaje ya no afirma una reversión;
pide consultar el historial antes de reintentar. No cambia la transacción Oracle.

El nuevo flujo de GitHub Actions automatiza los controles sin SQL, JavaScript,
Compose e inicializador Windows; su ejecución remota se consulta en Actions y
no se presenta como una prueba con bases reales. No se reinició la demo ni se
trasladaron secretos o enrolamientos. El reinicio y acceso con teléfono real,
SMTP, recuperación operativa y QA de Dante siguen pendientes de su evidencia.

## Google Authenticator — rama codex/google-authenticator, 19/12/2026

Base main `0095b2d`. Resultados de esta adaptacion al proyecto; no se reutilizan
los recuentos de la demo como si fueran resultados de esta rama:

| Control | Resultado |
| --- | --- |
| Suite `tests`, imagen `nuam-totp-pr:0.7.0` sin red | 186 aprobadas en 3,105 s, sin SQL. |
| Suite completa `oracle_tests` | 180 aprobadas en 121,878 s con Oracle/MongoDB reales; esquema temporal exclusivo eliminado al terminar. Incluye 21 pruebas TOTP. |
| `python scripts/check_compose.py --oracle-local --totp` | Valido: clave montada solo en web, sin puertos de bases publicados. |
| Estado de modelos y migraciones con `MigrationAutodetector` sin conexion y traducciones desactivadas | Consistente; ninguna migracion adicional pendiente de generar. |
| Construccion Docker y collectstatic | Aprobadas. |

La primera comprobacion sin SQL detecto que el envoltorio de reenvio no declaraba
su metodo POST para el inventario de rutas. Se hizo explicito `require_POST` y se
repitio la suite completa sin SQL: 186 aprobadas. La ruta conservaba la proteccion
POST del flujo original; la declaracion exterior tambien queda comprobada.

No se migro el esquema de trabajo ni se desplego esta rama. No se trasladaron
claves ni enrolamientos de la demo. Pendientes: revision del grupo, telefono real,
reinicio conservando la clave, recuperacion operativa, SMTP real y QA de Dante.
Las pruebas automaticas no certifican aceptacion tributaria, produccion ni QA.
Ver [AUTENTICADOR_TOTP.md](AUTENTICADOR_TOTP.md).


## F5 — candidata integrada 0.7.0, 19/12/2026

Base main 9296b9c; integración de PR #15, #17 y #19. Comprobaciones de esta sesión,
con Python 3.14.7, Django 5.2.20 y las dependencias fijadas, sin sustituir Oracle:

| Control | Resultado |
| --- | --- |
| `python manage.py test tests --settings=tests.settings --noinput` en imagen candidata | 184 aprobadas en 4,746 s, sin SQL y con contenedor sin red. |
| Runner Compose `oracle-tests` | 159 aprobadas en 127,162 s; Oracle/MongoDB reales y esquema Oracle temporal, eliminado al terminar. |
| `node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs tests/atajos.test.cjs` | 14 aprobadas. |
| `python scripts/check_compose.py --oracle-local` | Válido, sin puertos Oracle/MongoDB publicados. |
| Construcción `nuam-web:0.7.0` y `collectstatic` | Aprobadas; incluye los nuevos estáticos y la página 500 compatible con CSP. |

La combinación inicial detectó una prueba del PR #15 que esperaba `type=number`;
se adaptó al campo `type=text` con teclado numérico incorporado por el PR #19.
La ejecución completa aprobada incluye esa adaptación. Se agregaron comprobaciones
de fechas imposibles, conservación de fechas anteriores a 1990 y de enteros pegados
sin transformación silenciosa. El mínimo 1990 no se aplica por decisión de Mauricio.

No se enviaron correos reales, no se instalaron migraciones en el esquema de
trabajo y no se actualizó la demo. No hubo acceso al QA de Dante: la instalación,
SMTP, validación en navegador, capturas y etiqueta final del commit probado quedan
pendientes en [DESPLIEGUE_QA_V070.md](DESPLIEGUE_QA_V070.md). No se suman estas
pruebas a resultados históricos ni se presentan como evidencia de QA remoto.

## A1 OTP por correo — rama feature/auth-2fa, 18/12/2026

Base `main` b48b036; imagen local `nuam-web:0.7.0`, Python 3.14.7,
Django 5.2.20 y dependencias fijadas sin cambios. Resultados de esta sesión:

| Control | Resultado |
| --- | --- |
| `python manage.py test tests --settings=tests.settings --noinput` en imagen 0.7.0 sin red | 161 aprobadas, sin SQL. |
| Runner `oracle-tests` de Compose, con los `.env` privados de la instalación local y `--no-deps` | 159 aprobadas en 135,740 s; Oracle/MongoDB reales y esquema Oracle temporal, eliminado al terminar. Sin migrar el esquema de trabajo. |
| `node --test tests/manual-decimal.test.cjs tests/manual-interaction.test.cjs` | 8 aprobadas. |
| `python scripts/check_compose.py --oracle-local` | Válido; sin puertos Oracle/MongoDB publicados. |
| Construcción Docker 0.7.0 y `collectstatic` | Aprobadas. |
| Detector de migraciones con `MigrationLoader(None)` y traducciones desactivadas | Modelos y migraciones coinciden, sin SQL. |

Las 28 pruebas nuevas se distribuyen en ocho sin SQL y veinte Oracle. Cubren
sesión pendiente, obligatoriedad ADMIN, activación opcional, hash, cero inicial,
expiración, cinco intentos, uso único, reenvío entre navegadores, bloqueo previo,
cambio de correo/clave/acceso, error SMTP, CSRF, redirecciones, invalidación de
sesiones ADMIN antiguas, comando de correo auditado y consumo simultáneo único.
Se adaptaron fixtures de administración al correo requerido.

La primera integración detectó que la lista de campos de auditoría debía admitir
nombre, correo, activación OTP y origen del comando; se corrigió antes de la
ejecución completa aprobada. Continúan prohibidos códigos, hashes y credenciales
en los snapshots. El `makemigrations --check` aislado sin DSN no pudo conectarse;
la coherencia se comprobó después con el detector sin SQL y la migración se
ejecutó en el esquema temporal del runner real.

Pendientes: envío SMTP real y recepción/spam, revisión de Montserrat y ejecución
en QA de Dante con navegador/TLS. No se enviaron correos reales, no se desplegó
esta rama en la demo, no se aplicaron A2/A3 y no se modificó main. Estos resultados
no se suman a los históricos de las secciones siguientes.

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

## Revisión de roles y navegación (rama `feature/revision-roles-navegacion`)

Ejecutada el 11 de diciembre de 2026 sobre el commit `2303667`. Los totales de arriba
corresponden a la unificación (`a87a77d`); estos los incluyen y agregan las pruebas nuevas.

| Suite | Ambiente | Resultado |
| --- | --- | --- |
| `tests` | Python y dependencias locales, sin SQL | 135 pruebas aprobadas. |
| `oracle_tests` | Oracle Free 23.26.4 y MongoDB 8.0.38 reales, en un proyecto de Compose aparte | 139 pruebas aprobadas. |

Además, sobre una base Oracle con datos creados con `a87a77d`:

- La migración `auditoria.0009` se aplicó, se revirtió y se volvió a aplicar sin perder
  registros. El trigger quedó VALID y siguió rechazando UPDATE y DELETE con ORA-20001.
- REVISION reactivó una calificación anulada; reenviar la confirmación no la duplicó y quedó
  un solo registro `REACTIVA_MANUAL`. OPERADOR recibió 403 y REVISION de otro corredor, 404.
- Un CSV de OPERADOR con esa calificación anulada rechazó la fila. El mismo archivo, subido
  por ADMIN, mostró «Reactivar (anulada)» y la dejó vigente al confirmar.

No se probó con dos conexiones simultáneas la reactivación ni la anulación durante la
confirmación de un CSV; usan el mismo bloqueo de fila que modificar y anular.


## Integración de ingreso manual y cambios del grupo (12/12/2026)

Se integraron `feature/ux-ingreso-manual` y `main` en `fe146c2`, conservando
roles, reactivación, reglas de CSV, cabecera y etiquetas de revisión del grupo.
Los conflictos se limitaron a la plantilla de ingreso y sus pruebas de presentación.
El botón de ceros usa el nuevo script con confirmación y deshacer; no se carga
el manejador anterior en este formulario.

| Suite | Ambiente | Resultado |
| --- | --- | --- |
| `tests` | Imagen Docker y dependencias fijadas, sin SQL | 139 pruebas aprobadas. |
| `oracle_tests` | Oracle Free y MongoDB reales; esquema temporal aislado | 139 pruebas aprobadas. |
| `node --test tests/manual-decimal.test.cjs` | Node local, sin dependencias adicionales | 5 pruebas aprobadas. |

También aprobaron la construcción Docker, las comprobaciones de sintaxis JavaScript,
`git diff --check`, `scripts/check_compose.py --oracle-local` y el escaneo contra
los secretos locales. Las respuestas 403, 404 y 503 de las pruebas negativas son
resultados previstos por la suite. No se cambiaron credenciales ni se borraron
los datos de la aplicación para ejecutar estas pruebas.

El recorrido visual previo y sus límites están en [INGRESO_MANUAL_UX.md](INGRESO_MANUAL_UX.md).
Las pruebas locales no sustituyen la evidencia pendiente del QA de Dante.


Correcciones posteriores de la revisión de interfaz, sin cambios de backend:
140 pruebas sin SQL y 8 pruebas Node aprobadas. Se añadieron comprobaciones del
límite de actualización, retiro de errores corregidos y errores cruzados al cambiar
la base. Una prueba Django confirma que los ceros iniciales se aceptan igual que
antes. Las 139 pruebas con Oracle/MongoDB corresponden al backend integrado, que
no cambió en esta corrección de JavaScript.
