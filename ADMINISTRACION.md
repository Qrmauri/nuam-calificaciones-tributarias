# Administración del sistema

ADMIN requiere un segundo paso para ingresar. Sin autenticador configurado se
usa el código por correo; con [Google Authenticator](docs/AUTENTICADOR_TOTP.md)
activo, se usa el código del teléfono. En **Gestionar usuarios** se registra nombre/correo y se habilita OTP
opcional para OPERADOR/REVISION; ADMIN siempre requiere un segundo paso aunque la opción esté
desmarcada. Los cambios de correo y de esta opción invalidan las sesiones y
verificaciones pendientes mediante la versión de acceso, y se auditan junto al
cambio en Oracle. Preparar el correo de los ADMIN existentes y SMTP antes de
desplegar: [guía OTP](docs/AUTENTICACION_OTP.md).

Actualización de la unificación 0.6.0: modificación, anulación e historial ya
están disponibles. La matriz siguiente describe los permisos vigentes; la evidencia
del 8 de diciembre se conserva como registro histórico. Ver [INTEGRACION.md](INTEGRACION.md)
y [docs/RESULTADOS_PRUEBAS.md](docs/RESULTADOS_PRUEBAS.md) para la verificación actual.

Ampliación autorizada el 2026-12-08 sobre la fase 5. ADMIN gestiona cuentas y
corredores, consulta la auditoría global y realiza las operaciones tributarias
implementadas dentro de un corredor seleccionado explícitamente en su sesión.
Esta decisión reemplaza el alcance inicial de ADMIN limitado a auditoría.

## Permisos vigentes

| Función implementada | OPERADOR | REVISION | ADMIN |
| --- | --- | --- | --- |
| Consultar calificaciones e informes CSV | Su corredor | Su corredor | Corredor seleccionado |
| Ingreso manual por montos o factores | Su corredor | No | Corredor seleccionado |
| Modificación y anulación local | No | Su corredor | Corredor seleccionado |
| Reactivar una anulada desde el historial | No | Su corredor | Corredor seleccionado |
| Historial por llave | Su corredor | Su corredor | Corredor seleccionado |
| Subir CSV y crear/actualizar por llave | Su corredor | No | Corredor seleccionado |
| Reactivar una anulada por CSV | No; la fila se rechaza | No | Corredor seleccionado, con aviso |
| Confirmar o cancelar cargas | Propias, de su corredor | No | Cualquier autor, del corredor seleccionado |
| Consultar auditoría | No | Su corredor | Global, incluso con corredor activo |
| Crear usuarios, cambiar rol/estado y restablecer contraseña | No | No | Sí |
| Crear o renombrar corredores | No | No | Sí |
| Editar conceptos provisionales del catálogo | No | No | Sí, con auditoría |
| Seleccionar contexto de operación | Asignado a su cuenta | Asignado a su cuenta | Selector explícito |
| Editar o borrar logs | No | No | No |

La modificación manual y la anulación tienen revisión/confirmación y control de
versión. Una corrección de Bolsa crea o reactiva la versión local; la fuente queda
intacta. El historial se limita al corredor de sesión. La sincronización con Bolsa
real sigue pendiente; solo existen fuentes ficticias para demostrar la prevalencia.
Las fórmulas provisionales y el bloqueo de F34–F37 se conservan.

### Calificaciones anuladas

- **CSV del OPERADOR:** no reactiva una calificación anulada. La fila se rechaza e indica
  que fue anulada; las demás filas válidas de la carga siguen su curso.
- **CSV de ADMIN:** puede reactivarla. La previsualización lo avisa antes de confirmar.
- **Anulación por error:** REVISION, en su corredor, o ADMIN, en el corredor elegido, la
  reactivan desde el historial. Vuelve con los datos que tenía al anularse y la acción
  queda en la auditoría.

### Por qué ADMIN debe elegir un corredor

Toda calificación pertenece a un corredor y ADMIN no tiene uno asignado. Elegirlo antes
de operar evita trabajar en la empresa equivocada, y cada cambio de corredor queda
auditado. La gestión de cuentas, el catálogo y la auditoría global no lo necesitan.

## Uso

1. Iniciar sesión con una cuenta ADMIN y abrir **Administración**.
2. **Gestionar corredores** permite crear o renombrar, conservando identidad e historial.
3. **Cambiar corredor** establece el contexto de sesión mediante un POST validado y
   auditado. La cabecera identifica el corredor activo. Elegir administración global
   quita el contexto de operación, conservando la gestión y auditoría globales.
4. **Gestionar usuarios** permite crear, editar y activar/desactivar cuentas, cambiar
   roles y restablecer contraseñas. Los usuarios OPERADOR/REVISION nuevos se asignan
   al corredor activo; ADMIN siempre tiene perfil global, sin corredor asignado.
5. Al editar, se conserva el corredor del usuario. Para trasladarlo, seleccionar el
   nuevo corredor y marcar **Asignar al corredor activo**. Convertir ADMIN a un rol
   local también exige un corredor activo. No hay campo de corredor arbitrario en
   el formulario de cuentas ni en calificaciones/CSV.
6. Calificaciones y cargas usan exclusivamente el contexto de sesión. Incluso ADMIN
   recibe 404 al consultar un ID de otro corredor hasta cambiar explícitamente de contexto.
   Desde auditoría global se puede identificar el corredor para seleccionarlo.

### Cuenta `administrador`

La cuenta ADMIN de demostración se llama `administrador`. En las bases creadas antes se
llama `auditor`, y ninguna actualización la renombra. Para cambiarla, ingresar con ella,
abrir **Administración → Usuarios**, editarla y escribir `administrador` como nombre de
usuario. La contraseña no cambia, la sesión actual se conserva y el cambio queda auditado.
No crear una segunda cuenta ADMIN: `crear_usuarios_demo` se detiene si encuentra `auditor`.

Las credenciales locales siguen en el archivo privado generado en cada equipo, excluido
de Git, Docker y el ZIP. Ese archivo no se actualiza al renombrar: seguirá diciendo `auditor`.

## Consistencia y sesiones

- Altas y cambios administrativos se confirman con su LogOperacion en una misma
  transacción Oracle. Si falla el log, se revierte el cambio. El selector persiste
  también la sesión Oracle dentro de esa transacción y restaura su estado en memoria
  ante un error. MongoDB mantiene solo los informes CSV.
- Los logs administrativos identifican entidad, objetivo y actor, con los valores
  anteriores/nuevos permitidos. No contienen contraseñas, hashes de contraseña ni
  tokens. Los logs tributarios mantienen corredor y calificación. REVISION local
  no puede consultar eventos administrativos globales.
- Los formularios están protegidos con CSRF y una firma con caducidad de 30 minutos,
  actor, contexto y versión. Un registro modificado desde otra pantalla debe revisarse
  nuevamente. Los enlaces de retorno del selector pertenecen a una lista fija.
- Cambiar usuario, rol, corredor, estado o contraseña incrementa `version_acceso` e
  invalida las sesiones anteriores. Si ADMIN modifica su propio nombre o contraseña,
  conserva únicamente la sesión actual. Las contraseñas usan el hash de Django y sus
  validadores; los campos no vuelven a mostrar el texto introducido tras un error.
- Ningún ADMIN puede desactivarse o retirarse su propio rol. La gestión bloquea los
  administradores activos en orden estable y revalida al actor para evitar que dos
  administradores se desactiven mutuamente dejando el sistema sin acceso.
- Se desactivan cuentas en lugar de borrarlas. No se incluye borrado de corredores
  ni de auditoría, para conservar referencias e historial. `is_staff` o `is_superuser`
  no sustituyen el rol de negocio y no se exponen en los formularios.

La actualización del hash de autenticación fuerza un nuevo inicio de sesión en las
sesiones creadas antes de esta entrega. Las contraseñas almacenadas no se reemplazan.
Las migraciones agregan versiones a Usuario/Corredor y permiten las nuevas entidades
administrativas en el log; conservan los registros anteriores y su trigger inmutable.

## Archivos principales

| Área | Archivos |
| --- | --- |
| Gestión | `cuentas/admin_services.py`, `admin_forms.py`, `admin_views.py`, `urls.py` y cinco nuevas plantillas/paginación. |
| Acceso y contexto | `cuentas/access.py`, `models.py`, `middleware.py`, `decorators.py`, `context_processors.py`, migración `0002`. |
| Auditoría | `auditoria/models.py`, `services.py`, `views.py`, migración `0005`, listado/detalle y plantilla administrativa. |
| Operación tributaria | Servicios/vistas manuales y de cargas permiten ADMIN dentro del contexto seleccionado. |
| Entorno | Compose utiliza `nuam-web:0.6.0`, con WhiteNoise fijado ni puertos de bases publicados. |
| Verificación | Nuevas pruebas de alcance, servicios, HTTP, transacciones y concurrencia. |

## Comandos para actualizar y probar

Desde este repositorio y con el entorno local existente, sin regenerar secretos ni repetir seed:

```powershell
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 test
python manage.py test tests --settings=tests.settings --noinput
python scripts/check_compose.py --oracle-local
```

El comando Python requiere las dependencias instaladas. Las pruebas de integración
usan un esquema Oracle temporal separado y documentos MongoDB identificados como
pruebas. No se utiliza SQLite. La aplicación local de este equipo está en
<http://127.0.0.1:18000/cuenta/ingresar/>; cada integrante configura WEB_PORT.

## Evidencia ejecutada — 2026-12-08

- **103 pruebas sin SQL** y **79 pruebas de integración** aprobadas con Oracle Free
  y MongoDB reales. Incluyen acceso por rol, CSRF, aislamiento de informes y datos,
  invalidación de sesiones, formularios vencidos y revalidación del actor al escribir.
- Se comprobó rollback de un usuario por fallo real de FK diferida del log en COMMIT.
  Dos administradores intentando desactivarse mutuamente dejan uno activo y un solo log.
- Migraciones aplicadas al entorno local: se comparó el contenido anterior/posterior
  de cinco cuentas y sus contraseñas, dos corredores, cinco calificaciones, 130 factores,
  cinco cargas y seis logs; se conservaron intactos. No hay migraciones faltantes.
- Navegador real: gestión de usuarios/roles/corredores, restablecimiento de contraseña,
  sesiones invalidadas, selección de contexto, ingreso manual y CSV de otro autor como
  ADMIN. Aislamiento al cambiar de corredor; auditoría global inaccesible a REVISION local.
  Formularios y tablas revisados a 320/768/1024/1440 px, sin desborde de página.
- Las demostraciones son ficticias; la cuenta nueva de prueba quedó desactivada.
  Se comprobaron ambas conexiones y Compose sin publicar puertos de bases ni secretos.

No se probaron producción, carga sostenida, restauración de respaldo ni un corte real
de red durante COMMIT. Los fallos inyectados y las FK reales se distinguen en las pruebas.

## Glosario para exponer

| Término | Explicación |
| --- | --- |
| Rol | Grupo de acciones permitidas; ADMIN, OPERADOR o REVISION. |
| Contexto de operación | Corredor activo guardado en la sesión del administrador. |
| Administración global | Gestión de cuentas/corredores y auditoría de todos los corredores. |
| Autorización | Verificación del permiso antes de consultar o cambiar información. |
| Versión de acceso | Contador que invalida sesiones antiguas cuando cambian los permisos. |
| Desactivación | Retirar acceso conservando la cuenta y su historial. |
| Control optimista | Rechazar un formulario si el registro cambió desde que se abrió. |
| Bloqueo de filas | Oracle reserva registros mientras una transacción verifica y cambia datos. |
| Hash de contraseña | Representación calculada para verificar una clave sin guardar su texto original. |
| Auditoría inmutable | Historial que se agrega y consulta, sin editar ni borrar sus entradas. |

Pendientes: revisión del grupo, homologación y aprobación de reglas por nuam,
despliegue/HTTPS, respaldo y restauración, políticas de retención y separación de
privilegios de base para producción. Esta entrega se limita al desarrollo local.
