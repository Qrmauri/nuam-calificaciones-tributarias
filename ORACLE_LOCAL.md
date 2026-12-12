# Oracle local y cuentas de desarrollo

Esta guía describe la incorporación original de Oracle. Para actualizar a 0.6.0,
seguir [README.md](README.md) e [INTEGRACION.md](INTEGRACION.md); las cifras de pruebas
inferiores son históricas. ADMIN ahora gestiona el sistema y opera en un corredor
seleccionado. Ver [resultados actuales](docs/RESULTADOS_PRUEBAS.md). No repetir `seed`
al actualizar una base existente.

Integración realizada el 7 de diciembre de 2026, sobre la rama de cálculo de fase 3.
Este perfil usa una instancia nueva de Oracle Free en Docker; no altera otra base
de datos que el grupo tenga instalada. Los permisos actuales de ADMIN se conservan.

## Qué se integra

- Oracle Free `23.26.4-slim`, fijado además por digest en `compose.oracle.yaml`.
- Base pluggable `FREEPDB1`, con esquema `NUAM_APP` para Django y volumen persistente.
- Oracle y MongoDB permanecen en la red interna de Compose, sin puertos publicados.
- La cuenta administrativa de Oracle solo se entrega al servicio Oracle y al runner
  optativo de integración; nunca al servidor web.
- El perfil externo original continúa disponible mediante `compose.yaml`.

## Inicio en un equipo nuevo

Desde la carpeta del proyecto, con Docker Desktop en modo Linux y Python instalado:

```powershell
python scripts/init_env.py
python scripts/init_oracle_env.py
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 seed
```

Si alguno de los archivos de entorno ya existe, conservarlo: los generadores no
sobrescriben contraseñas. El primer arranque descarga la imagen y prepara la base;
el comando espera hasta diez minutos a que los servicios estén saludables.

El script usa este perfil, que también puede invocarse directamente desde otra shell:

```text
docker compose --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml --profile oracle-local up -d --build --wait --wait-timeout 600
```

Los demás comandos se ejecutan con los mismos archivos y perfil. Usar únicamente
`docker compose up` selecciona la configuración de Oracle externo, no esta instancia.

## Dónde están las contraseñas

- `.env.oracle.local`: credenciales de la base local, generadas de forma aleatoria.
- `.secrets/usuarios-desarrollo.json`: contraseñas individuales de las cuentas de aplicación.
- Ambos se excluyen de Git, del ZIP y del contexto Docker. No se imprimen en consola.

Las cuentas de aplicación se crean solo cuando se ejecuta `seed`:

| Usuario | Rol | Corredor |
| --- | --- | --- |
| operador_a | OPERADOR | Corredor Demo A |
| revision_a | REVISION | Corredor Demo A |
| operador_b | OPERADOR | Corredor Demo B |
| revision_b | REVISION | Corredor Demo B |
| administrador | ADMIN | Gestión global y operación con selección de corredor |

Son identidades ficticias para revisar el flujo con el grupo, sin asignación personal.
Cada contraseña es distinta. Ninguna cuenta tiene `is_staff` ni `is_superuser`.
No se habilita el panel de administración de Django.

En las bases creadas antes, la cuenta ADMIN se llama `auditor`. Se renombra en
**Administración → Usuarios**; `seed` se detiene si la encuentra, para no crear otro ADMIN.

El aprovisionamiento conserva usuarios y archivos existentes: se niega a sobrescribir
o restablecer contraseñas. Si falla la escritura del archivo privado antes de confirmar,
la transacción de creación no se confirma y el archivo nuevo se retira.

## En este equipo

Se completaron `up`, `migrate` y `seed`. El `.env` del equipo usa el puerto 18000:
<http://127.0.0.1:18000/cuenta/ingresar/>.
Las credenciales ya están en `.secrets/usuarios-desarrollo.json`; no repetir `seed`.
En otro equipo el puerto depende de `WEB_PORT` en su `.env`.

```powershell
.\scripts\oracle_local.ps1 status
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 test
```

`test` ejecuta las pruebas reales en un esquema temporal de Oracle, usando SYSTEM
solo para crearlo y eliminarlo. Django se conecta después al usuario temporal durante
las pruebas. No se elevan los permisos del esquema NUAM_APP de la aplicación.
No ejecutar este runner contra una base compartida o productiva.

Desde fase 5, el runner usa también el usuario de aplicación de MongoDB para
probar informes reales. Crea documentos ficticios con UUID propios en la base
MongoDB local y elimina solo esos documentos al terminar cada prueba; no vacía
colecciones ni usa las credenciales administrativas de MongoDB.

Para las pruebas sin base de datos, con el perfil local activo:

```text
docker compose --env-file .env --env-file .env.oracle.local -f compose.yaml -f compose.oracle.yaml --profile oracle-local exec web python manage.py test tests --settings=tests.settings
```

## Verificación inicial de cuentas — 2026-12-07

- Conexión Oracle y MongoDB reales: `ok`.
- Migraciones de contenttypes, auth, cuentas y sesiones aplicadas a NUAM_APP.
- 73 pruebas sin base de datos aprobadas en Windows y Docker Linux.
- 11 pruebas reales Oracle aprobadas y esquema temporal retirado por el runner.
- Creación real de dos corredores y cinco usuarios con contraseñas individuales.
- Comprobación HTTP de ingreso, CSRF, corredor de sesión y cierre de las cinco cuentas.
- Los parámetros de corredor ajenos se ignoran; ADMIN recibe 403 en la ruta local.
- Tras reiniciar únicamente Oracle, las cinco cuentas conservan sus contraseñas y
  vuelven a superar la comprobación HTTP de acceso y aislamiento.

Ese resultado corresponde a la integración inicial de cuentas y sesiones.
Las fases 4 y 5 añadieron calificaciones, auditoría, cargas e informes MongoDB.
La evidencia vigente está en [FASE_5.md](FASE_5.md): 97 pruebas sin SQL y
51 pruebas de integración con Oracle/MongoDB, incluidas transacciones y concurrencia.

## Persistencia y parada

```powershell
.\scripts\oracle_local.ps1 down
```

La parada conserva los volúmenes. No eliminar `oracle_data` ni cambiar contraseñas
solo editando los archivos de entorno de una base ya inicializada. El volumen no
sustituye respaldos. Las contraseñas deben rotarse explícitamente en la base y en
la configuración si el grupo decide cambiarlas.

Archivos nuevos: `compose.oracle.yaml`, `.env.oracle.example`,
`scripts/init_oracle_env.py`, `scripts/oracle_local.ps1`,
`cuentas/management/commands/crear_usuarios_demo.py`, `tests/test_oracle_local.py`
y `oracle_tests/test_demo.py`. También se ajustaron configuración, exclusiones y
validación de Compose. No se modificó el vault de Obsidian.

Referencias: [imagen Oracle Free](https://github.com/gvenzl/oci-oracle-free),
[Oracle con Django 5.2](https://docs.djangoproject.com/en/5.2/ref/databases/#oracle-notes).
