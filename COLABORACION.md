# Trabajo del grupo en GitHub

`main` reúne el avance de fases 1–5, el administrador completo y las funciones
recuperadas de la segunda versión. Es la base de trabajo de la versión 0.6.0.
Consultar [README.md](README.md) para instalar y [INTEGRACION.md](INTEGRACION.md)
para entender la unificación. Las ramas y documentos de fases conservan su historia.

## Compartir con los integrantes

Repositorio privado: <https://github.com/Qrmauri/nuam-calificaciones-tributarias>.
El propietario agrega las cuentas de sus compañeros en **Settings → Collaborators**.
Cada integrante debe aceptar la invitación; compartir el enlace no concede acceso.

En un computador nuevo, clonar desde **Code** y seguir el inicio del README.
Cada equipo genera sus propios secretos y cuentas ficticias. No compartir `.env`,
contraseñas, respaldos de la base ni datos tributarios reales por GitHub.

## Actualizar una instalación existente

Conservar los archivos privados y los volúmenes. No repetir `seed` para actualizar.
Revisar cambios locales antes de traer la versión del grupo:

```powershell
git status
git switch main
git pull --ff-only
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 check
```

Si hay cambios locales, guardarlos en su propia rama antes de cambiar de rama.
El esquema alternativo se rechaza antes de migrar; no usar `--fake` ni eliminar
volúmenes para saltar esa protección. Ver INTEGRACION.md.

## Trabajar en una mejora

```powershell
git switch main
git pull --ff-only
git switch -c feature/nombre-de-la-tarea
# Editar y ejecutar las pruebas indicadas en README.md.
git add archivo_modificado
git commit -m "feat: describir la mejora"
git push -u origin feature/nombre-de-la-tarea
```

Abrir un pull request hacia `main`, explicar el cambio y sus pruebas, y solicitar
revisión de otro integrante. No usar push forzado sobre ramas compartidas.
La validación del grupo y de nuam sigue pendiente; las pruebas técnicas no certifican
las fórmulas tributarias ni la preparación para producción.
