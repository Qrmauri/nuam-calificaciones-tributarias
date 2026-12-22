# Contexto compartido del grupo

## Control de acceso — rama `feature/control-acceso`, 22/12/2026

Desde main `4f87330`, a pedido del profesor: un enlace interno abierto en otro
navegador no da acceso. El grupo decidió responder el mismo 404 de una dirección
inexistente, para no confirmar que algo existe; el 403 queda para un rol sin permiso.
Las rutas nacen protegidas; las públicas están en
`RUTAS_PUBLICAS` de `cuentas/control_acceso.py`. Cada sesión queda ligada al
navegador que ingresó y cada rechazo deja una línea en el log. Si solo cambia el
User-Agent (vista de tablet), se vuelve al ingreso. Al actualizar, las
sesiones abiertas deben ingresar de nuevo. Roles, corredores y el 404 de registros
ajenos no cambian. Además, gunicorn usa hilos: una conexión sin uso ya no da un error
500 ni detiene la aplicación. Ver [SEGURIDAD.md](SEGURIDAD.md#control-de-acceso).

## Pendientes de usabilidad — rama `feature/pendientes-usabilidad`, 22/12/2026

Desde main 4f87330, a pedido de Montserrat. Solo cambia la presentación en escritorio y tablet:

- Historial: tabla con rótulos de pantalla en vez de JSON. Un alta muestra sus datos; las demás
  operaciones, solo lo que cambió. Auditoría conserva el registro completo sin cambios.
- Modificar: los campos que identifican el registro se ven grises, con borde punteado y «(no editable)».
- Consulta: tabla resumida de 10 columnas por defecto; «Ver todos los factores» (`?vista=completa`)
  muestra la tabla anterior con F8–F37 y conserva los filtros.

Sin cambios en permisos, cálculo, datos ni migraciones. Pruebas en `tests/test_pendientes_usabilidad.py`;
falta ejecutar `oracle_tests` con Oracle/MongoDB.

## Versión tablet (A4) — rama `feature/tablet`, 19/12/2026

Desde main 581e800. Solo plantillas y CSS (`static/css/tablet.css`): menú lateral
plegable, tablas con primera columna fija, controles de 44 px y pantallas de acceso.
Sin cambios en permisos, datos, migraciones ni reglas. Ver [TABLET.md](TABLET.md).

## Actualización conservando TOTP

Mauricio solicita corregir los hallazgos de la revisión de main `581e800` e
integrarlos mediante PR para que el grupo actualice sin perder el autenticador.
El inicializador incluye el complemento TOTP al encontrar la clave original y
bloquea una recreación que omitiría un montaje existente. Un marcador privado
conserva la protección tras detener y eliminar los contenedores con `down`.
No se regeneran claves, usuarios, datos ni volúmenes. Un montaje desde otra ruta
se detiene para que el responsable conserve su configuración original.

Los errores de modificación, anulación y reactivación informan un resultado no
confirmado y piden revisar el historial: una desconexión durante COMMIT no prueba
que Oracle haya revertido. Las transacciones y su auditoría no cambian.
Se agrega CI sin SQL, JavaScript, Compose e inicializador con Docker simulado.
Oracle/MongoDB reales siguen siendo controles separados; QA de Dante y aceptación
de nuam no quedan acreditados por esta integración. Ver
[resultados](RESULTADOS_PRUEBAS.md) y [actualización](../COLABORACION.md#actualizar-una-instalación-existente).

## Google Authenticator — integración autorizada, 19/12/2026

Mauricio autoriza integrar el PR #21 a `main` para que el grupo pueda usarlo
y Dante lo revise posteriormente en QA. La fusión no acredita esa validación.

Desde main 0095b2d, Mauricio solicita incorporar el autenticador probado como
prototipo local. La función se adapta a `cuentas`: modelo AutenticadorTOTP,
migración 0005, servicios y vistas TOTP. Cuenta enrolada: contraseña + teléfono;
las demás conservan su método de correo vigente. La clave Fernet se genera por
instalación, se conserva y se monta con `compose.totp.yaml`. No se trasladan
claves, QR ni usuarios de la demo y no se modifica esa instalación con este PR.

La activación requiere contraseña y un código válido, e invalida sesiones con
auditoría atómica Oracle. El QR se limita a la sesión que confirmó la contraseña.
Permisos, corredor y reglas tributarias permanecen iguales. QA, enrolamiento
con teléfono y recuperación operativa quedan pendientes. Ver
[AUTENTICADOR_TOTP.md](AUTENTICADOR_TOTP.md) y los resultados de esta rama en
[RESULTADOS_PRUEBAS.md](RESULTADOS_PRUEBAS.md). Las notas anteriores son historia.

## Integración F5 — 19/12/2026

Base main 9296b9c y PR #15 (CSP), #17 (OTP) y #19 (formularios/teclado), con
los commits y créditos de sus autores conservados. La candidata pasó 184 pruebas
sin SQL, 159 con Oracle/MongoDB reales en esquema temporal y 14 JavaScript.
Compose y construcción de imagen 0.7.0 válidos. Se adaptó una prueba de widget
del PR #15 al campo de texto numérico del PR #19.

Mauricio confirmó conservar fechas válidas anteriores a 1990; el mínimo queda
como propuesta pendiente de nuam, sin bloqueo. El JS conserva los enteros pegados
y señala errores en vez de convertir, por ejemplo, `-1.5e3` en `153`.

Sin acceso al servidor: QA de Dante, SMTP real, capturas y etiqueta final v0.7.0
siguen pendientes. No se migró el esquema de trabajo ni se actualizó la demo.
Ver [procedimiento QA](DESPLIEGUE_QA_V070.md) y [nota Eval 4](NOTA_EVAL4_V070.md).
La preparación A1 y las notas siguientes se conservan como contexto histórico.

## Cambio preparado el 18/12/2026: A1 OTP por correo

Rama `feature/auth-2fa`, basada en `main` b48b036, versión 0.7.0:
verificación de seis dígitos tras la contraseña, obligatoria para ADMIN y opcional
para OPERADOR/REVISION mediante gestión de usuarios. Se conserva Usuario, Oracle,
las rutas de ingreso, el backend de bloqueo y el aislamiento por corredor.
Ver [AUTENTICACION_OTP.md](AUTENTICACION_OTP.md) para la migración incremental,
preparación de los correos ADMIN existentes, SMTP privado y pruebas.

Verificación local de esta rama: 161 pruebas sin SQL, 159 de integración con
Oracle/MongoDB en esquema temporal, ocho pruebas JavaScript y Compose válidos.
Estos resultados no son pruebas de QA de Dante ni de envío SMTP real. No se
desplegó sobre la demo o el esquema de trabajo; A2 y A3 no forman parte de A1.
Las notas siguientes son contexto histórico de la base anterior.

Actualizado el 12/12/2026. Base funcional revisada: `05a9c34` de `main`, versión
0.6.0. Este documento es un punto de partida: comprobar siempre la rama y el
código actual. Las instrucciones comunes están en [AGENTS.md](../AGENTS.md).

## Qué está implementado

Proyecto Integrado de INACAP: Mantenedor de Calificaciones Tributarias de nuam.
Monolito Django con Oracle como fuente de verdad y MongoDB para informes CSV.
Docker Compose permite reproducir el entorno en cada computador; no conecta
automáticamente las bases de todos los integrantes.

| Dónde buscar | Responsabilidad |
| --- | --- |
| `calificaciones/` | Consulta, ingreso manual por montos/factores, revisión, confirmación, modificación, anulación, reactivación e historial. |
| `calculo/` y `catalogo/factores.py` | Cálculo decimal y reglas provisionales `desarrollo-1`. |
| `cargas/` | Plantillas de montos/factores, validación, previsualización, confirmación por fila y reanudación. |
| `cargas/repositories/mongo.py` | Repositorio PyMongo; colección `informes_validacion`, con filtro por corredor. |
| `cuentas/` | Sesiones, permisos, administración completa y selector de corredor de ADMIN. |
| `auditoria/` | Registros inmutables, en la misma transacción Oracle que el cambio. |
| `scripts/` y `ORACLE_LOCAL.md` | Instalación, secretos locales, verificación y runner de Oracle Free. |

El ingreso manual tiene una interfaz simplificada y ajustes explícitos de factores.
Los montos/base originales se conservan; recalcular pide confirmar el descarte
de ajustes. Las fuentes ficticias de Bolsa son de lectura; las correcciones son
locales al corredor. No existe sincronización real con Bolsa.

Usar la matriz de [ADMINISTRACION.md](../ADMINISTRACION.md): ADMIN tiene gestión
global y auditoría global; para operar calificaciones o cargas selecciona un
corredor. OPERADOR no modifica manualmente ni anula; sí crea/actualiza por CSV
en su corredor. REVISION revisa, modifica, anula y reactiva, sin subir CSV.

CSV actual: UTF-8, separador `;`, punto decimal, fecha DD-MM-AAAA, máximo 1 MiB
y 500 filas. Descargar plantillas de la aplicación; los campos de montos usan
`m8`…`m37` y los de factores `f8`…`f37`. F34–F37 deben quedar vacíos.
La cabecera y totales CARGA quedan en Oracle, el informe en MongoDB. No existe
transacción distribuida entre bases; la reanudación consulta los logs Oracle.

## Evidencia y pendientes

El [registro de pruebas](RESULTADOS_PRUEBAS.md) documenta 140 pruebas sin SQL,
139 con Oracle/MongoDB y 8 JavaScript para la integración y correcciones de interfaz.
Son resultados históricos de distintos controles; no implican una nueva ejecución
ni deben sumarse a los recuentos antiguos del mismo archivo.

El **QA de Dante** automatizado aprobó `main 58870f3` el 22/12/2026, con PF-01,
PF-02, PS-01 y PS-02 (84 comprobaciones; el bloqueo por cinco intentos quedó sin
ejecutar allí). Siguen pendientes el autenticador con teléfono real, Gmail,
tablet y teléfono físicos y la etiqueta final. No inventar URL ni credenciales.

Pendiente de nuam: aceptación de HU08/DJ1948, año/versión de la plantilla,
homologación, fórmulas completas, redondeo definitivo, reglas de F34–F37 y
rango de la fecha de pago (desde el 22/12/2026 el grupo rechaza fechas
posteriores a hoy, por validar). `ROUND_HALF_UP` y el contrato CSV siguen siendo
propuestas de desarrollo. El mínimo de fecha 01-01-1990 propuesto en el PR #19
no se aplica: Mauricio confirmó conservar las fechas históricas válidas durante
la integración del 19/12/2026. Ver [REVISION_FORMULARIOS.md](REVISION_FORMULARIOS.md).
Una planilla antigua con encabezados como `Monto_08` y `FechaPago` no coincide
con el CSV actual: falta decidir y validar cómo homologarla, sin cambiar el
contrato automáticamente.

La revisión complementaria de HU08 produjo un kit local con 8 CSV ficticios y
12 comprobaciones adicionales. Ese kit no forma parte de las suites de `main`
ni acredita aceptación de nuam; solicitar el anexo al grupo si se necesita.
También quedan la integración real de Bolsa y la preparación para producción
(restauración de respaldos, operación y pruebas de carga).

## Cómo continuar sin el chat anterior

Leer [README.md](../README.md) para instalar/actualizar y
[COLABORACION.md](../COLABORACION.md) para trabajar con otra IA.
Las notas de Obsidian, Drive y conversaciones personales no se sincronizan
con el repositorio. Incorporar decisiones aprobadas a este archivo en el PR
que las implementa; dejar evidencia y tareas concretas en su descripción.
No subir documentos de cliente o datos reales sin autorización para compartirlos.
