# Trabajo del grupo en GitHub

Repositorio privado: <https://github.com/Qrmauri/nuam-calificaciones-tributarias>.
La fase 1 está en `main`. El avance de fase 2 está en
[`feature/usuarios-roles-corredor`](https://github.com/Qrmauri/nuam-calificaciones-tributarias/tree/feature/usuarios-roles-corredor)
para revisión y posterior comprobación con Oracle.
La fase 3 está en `feature/calculo-factores`, construida sobre la rama de fase 2.
Su revisión debe comparar contra esa rama para mostrar únicamente cálculo y validaciones.
La validación de la homologación sigue pendiente de nuam.

Actualización: la rama `feature/oracle-desarrollo` integra Oracle Free local y permite
que cada integrante genere sus propias credenciales; ver [ORACLE_LOCAL.md](ORACLE_LOCAL.md).
La homologación tributaria sigue pendiente. No compartir el archivo de contraseñas
en GitHub ni reutilizar las contraseñas de otro equipo.

La fase 4 está en `feature/ingreso-consulta-calificaciones`, sobre
`feature/oracle-desarrollo`. Incluye ingreso manual, consulta y auditoría en Oracle.
Comparar su revisión contra esa rama y seguir [FASE_4.md](FASE_4.md).
Las revisiones siguen separadas, sin fusionar automáticamente a `main`.

La fase 5 está en `feature/cargas-csv-mongodb`, sobre
`feature/ingreso-consulta-calificaciones`. Agrega CSV de montos/factores, informes
MongoDB y MERGE con auditoría por fila en Oracle. Ver [FASE_5.md](FASE_5.md).

La ampliación de ADMIN está en `feature/administrador-completo`, sobre
`feature/cargas-csv-mongodb`: gestión de usuarios/corredores y operación tributaria
por contexto explícito de sesión. Consultar [ADMINISTRACION.md](ADMINISTRACION.md).

## Compartir con los integrantes

En GitHub, abrir el repositorio y entrar a **Settings → Collaborators → Add people**.
Invitar a cada integrante usando su usuario GitHub. Cada persona debe aceptar la
invitación. El enlace de un repositorio privado por sí solo no da acceso.

No se invita automáticamente a personas sin que el propietario indique sus cuentas.

## Preparación en cada computador

1. Aceptar la invitación y clonar la URL HTTPS que muestra GitHub en **Code**.
2. Ejecutar `python scripts/init_env.py` desde la carpeta del proyecto.
3. Seguir ORACLE_LOCAL.md para generar secretos propios y preparar Oracle Free local,
   o configurar una instancia externa autorizada.
4. Revisar ADMINISTRACION.md para actualizar las migraciones y ejecutar las pruebas.

Cada integrante genera sus secretos locales. No enviar `.env`, contraseñas, wallets de
Oracle, certificados privados ni datos tributarios reales al repositorio o al chat.

Para revisar el avance más reciente después de clonar:

```powershell
git fetch origin
git switch --track origin/feature/administrador-completo
```

## Flujo de cambios

Mantener la base estable en `main`. Para cada tarea:

```powershell
git switch main
git pull --ff-only
git switch -c feature/nombre-de-la-tarea
# Editar y ejecutar las pruebas indicadas en README.md.
git add archivo_modificado
git commit -m "feat: describir la mejora"
git push -u origin feature/nombre-de-la-tarea
```

Abrir un pull request hacia `main`, explicar qué cambió y qué se probó, y pedir
revisión a otro integrante. No usar push forzado sobre ramas compartidas.

Las ramas anteriores se conservan para revisar cada fase. Las pruebas de cuentas y
calificaciones ya se ejecutaron contra Oracle Free local; queda la revisión del grupo
y la validación funcional de nuam. Esas comprobaciones no equivalen a una certificación
de las fórmulas tributarias ni a un despliegue de producción.
