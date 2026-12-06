# Trabajo del grupo en GitHub

Destino solicitado: repositorio privado bajo la cuenta `Qrmauri`.
La URL final se confirma una vez creado y publicado; este documento no acredita una
publicación que todavía no se haya verificado.

## Compartir con los integrantes

En GitHub, abrir el repositorio y entrar a **Settings → Collaborators → Add people**.
Invitar a cada integrante usando su usuario GitHub. Cada persona debe aceptar la
invitación. El enlace de un repositorio privado por sí solo no da acceso.

No se invita automáticamente a personas sin que el propietario indique sus cuentas.

## Preparación en cada computador

1. Aceptar la invitación y clonar la URL HTTPS que muestra GitHub en **Code**.
2. Ejecutar `python scripts/init_env.py` desde la carpeta del proyecto.
3. Configurar la conexión Oracle de desarrollo localmente en `.env`.
4. Seguir los comandos del README y de FASE_2.md.

Cada integrante genera sus secretos locales. No enviar `.env`, contraseñas, wallets de
Oracle, certificados privados ni datos tributarios reales al repositorio o al chat.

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

La fase 2 permanece identificada en `feature/usuarios-roles-corredor` hasta completar
la comprobación de Oracle y la revisión del grupo. No confundir pruebas unitarias
aprobadas con una validación integrada en Oracle.
