# Fase 2: usuarios, roles y aislamiento por corredor

Registro histórico. El estado actual de la versión unificada 0.6.0 está en
[README.md](README.md) e [INTEGRACION.md](INTEGRACION.md), incluidos ADMIN completo
y las pruebas actuales. Las restricciones originales de esta entrega no sustituyen
esos documentos.

Actualización del 7 de diciembre de 2026: la integración Oracle pendiente de esta
entrega se completó en la instancia local aislada; ver [ORACLE_LOCAL.md](ORACLE_LOCAL.md).
El resto de este registro conserva el estado de la entrega original.

Estado: implementación preparada y 43 pruebas sin base de datos aprobadas tanto en
Windows como en el contenedor Linux `nuam-web:0.2.0`. La pantalla de ingreso se revisó
en el navegador y el servicio quedó saludable.
La conexión, las migraciones y las pruebas de integración en Oracle están pendientes;
el equipo decidió configurar su instancia de desarrollo posteriormente.

## Funciones implementadas

- Modelo `cuentas.Corredor` y usuario personalizado `cuentas.Usuario` sobre AbstractUser.
- Roles OPERADOR, REVISION y ADMIN; restricción relacional entre rol y corredor.
- Ingreso con Django, contraseñas con hash y cierre de sesión por POST con CSRF.
- El corredor se asigna a la sesión desde la cuenta autenticada; nunca desde GET/POST.
- Contexto validado en cada petición autenticada. Un corredor de sesión distinto del
  asignado a la cuenta invalida la sesión. El rol se lee del usuario autenticado.
- Política de permisos en el servidor y filtro reutilizable por corredor.
- Pantalla de cuenta y endpoint de consulta del propio corredor. No hay listado global.
- Comandos de aprovisionamiento local; no existe registro público ni gestión de cuentas
  desde el rol ADMIN de auditoría.

El rol ADMIN permite auditoría global de solo lectura. Ser superusuario técnico de
Django no permite saltarse la política de negocio. Las acciones enumeradas representan
la matriz del diseño; los módulos tributarios correspondientes aún no existen.

| Acción de negocio | OPERADOR | REVISION | ADMIN |
| --- | --- | --- | --- |
| Consultar calificaciones propias | Sí | Sí | No |
| Ingresar | Sí | No | No |
| Cargar archivo | Sí | No | No |
| Modificar / anular | No | Sí | No |
| Histórico / log local | No | Sí | No |
| Log global | No | No | Sí |

La actualización mediante CSV sigue pendiente de decisión con nuam; no se implementa
una excepción de permisos en esta fase.

## Uso cuando Oracle esté configurado

1. Completar ORACLE_DSN, ORACLE_USER y ORACLE_PASSWORD en el `.env` privado.
2. Comprobar la conexión y que el esquema sea exclusivo del proyecto.
3. Si ya existen tablas de Django de fase 1 con `auth.User`, detenerse antes de migrar:
   cambiar AUTH_USER_MODEL después de las primeras migraciones requiere un plan de datos.
   No borrar tablas ni usar `--fake` para forzar el historial.
4. En un esquema de desarrollo nuevo, revisar el plan y aplicar las migraciones.

```powershell
docker compose up -d --build --wait
docker compose exec web python manage.py check_connections --database oracle
docker compose exec web python manage.py migrate --plan
docker compose exec web python manage.py migrate
docker compose exec web python manage.py crear_corredor --nombre "Corredor de desarrollo A"
docker compose exec web python manage.py crear_usuario --username operador_a --rol OPERADOR --corredor ID_DEVUELTO
docker compose exec web python manage.py crear_usuario --username revision_a --rol REVISION --corredor ID_DEVUELTO
docker compose exec web python manage.py crear_usuario --username auditor --rol ADMIN
```

Sustituir `ID_DEVUELTO` por el identificador obtenido. Las contraseñas se solicitan
interactivamente, se validan y no se imprimen ni se pasan como argumentos. No hay
credenciales de demostración versionadas. Los comandos son aprovisionamiento técnico
local; el log tributario de operaciones corresponde a una fase posterior.

Abrir `/cuenta/ingresar/`. Tras ingresar se muestra `/cuenta/`.
`/cuenta/mi-corredor/` solo devuelve el corredor de la sesión de OPERADOR o REVISION.
Enviar `?corredor_id=otro` no altera el alcance. ADMIN obtiene 403 en esa ruta.

## Pruebas

```powershell
docker compose exec web python manage.py test tests --settings=tests.settings -v 2
```

Las 43 pruebas sin base de datos incluyen los 20 casos de fase 1 y 23 nuevos casos:
matriz de permisos, inyección de corredor por GET/POST, contexto ausente o inconsistente,
usuarios inactivos, superusuario sin privilegios de negocio adicionales, destino de
redirección externo, protección CSRF, logout por GET rechazado y hash de contraseña.
También se comprueba que las migraciones coincidan con los modelos sin acceder a Oracle.
Se usan dobles de prueba en las fronteras de persistencia y autenticación.

Se prepararon nueve pruebas de integración reales en `oracle_tests`. Para ejecutarlas
se requiere una conexión Oracle válida y permisos del runner para crear y eliminar un
esquema temporal de pruebas separado. Confirmarlo con quien administra Oracle antes
de ejecutar este comando. No usar un esquema preexistente como esquema temporal.

```powershell
docker compose exec web python manage.py test oracle_tests --settings=tests.oracle_settings --noinput -v 2
```

El usuario temporal predeterminado es `nuam_test_temporal` y su contraseña se genera
en memoria. Puede cambiarse con `ORACLE_TEST_USER` en el entorno del comando.
El runner crea y elimina recursos de prueba; no se ejecutó contra la instancia del
grupo. Las pruebas cubren login real, sesiones persistidas, aislamiento entre A y B,
restricción de base de datos, cuenta inactiva, cierre e invalidación de sesión.

La migración `0001_initial` fue generada desde los modelos sin consultar el historial
de una base Oracle; no se ha aplicado ni se declara validada en Oracle.

## Archivos principales creados o modificados

- `cuentas/models.py`, `access.py`, `middleware.py`, `forms.py`, `views.py`, `urls.py`.
- `cuentas/migrations/0001_initial.py` y comandos `crear_corredor` / `crear_usuario`.
- Plantillas de ingreso y cuenta en `cuentas/templates/cuentas/`.
- `config/settings.py`, `config/urls.py`, `config/views.py`, `compose.yaml`.
- `tests/test_cuentas.py`, `tests/oracle_settings.py`, `oracle_tests/test_cuentas.py`.
- `README.md`, este registro y `COLABORACION.md`.

## Límites pendientes

- Comprobar la integración real con Oracle cuando el equipo configure la conexión.
- El filtro preparado debe usarse en los futuros servicios de calificaciones y cargas;
  esta fase no demuestra aislamiento de módulos que aún no existen.
- Pantallas tributarias, cálculos, carga CSV, informes MongoDB y LogOperacion quedan
  para fases posteriores. La regla de transacción Oracle con auditoría sigue vigente.
- El backend de autenticación estándar no limita intentos fallidos. Antes de exponer
  el login fuera del entorno local, definir e implementar esa protección y HTTPS.

Referencias: [usuarios personalizados](https://docs.djangoproject.com/en/5.2/topics/auth/customizing/),
[autenticación y sesiones](https://docs.djangoproject.com/en/5.2/topics/auth/default/).
