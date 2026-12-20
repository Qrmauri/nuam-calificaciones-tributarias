# Trabajo del grupo en GitHub

`main` reúne el avance de fases 1–5, el administrador completo y las funciones
recuperadas de la segunda versión. Es la base de trabajo de la versión 0.7.0,
con código por correo y Google Authenticator opcional por cuenta.
Consultar [README.md](README.md) para instalar y [INTEGRACION.md](INTEGRACION.md)
para entender la unificación. Las ramas y documentos de fases conservan su historia.

## Compartir con los integrantes

Repositorio: <https://github.com/Qrmauri/nuam-calificaciones-tributarias>.
Para aportar cambios, el propietario agrega las cuentas de GitHub de sus compañeros
en **Settings → Collaborators**. Cada uno acepta su invitación y usa su propia
cuenta. Compartir el enlace no concede permiso de escritura. La visibilidad y
los accesos se revisan en Settings; esta guía no los cambia.

En un computador nuevo:

```powershell
git clone https://github.com/Qrmauri/nuam-calificaciones-tributarias.git
cd nuam-calificaciones-tributarias
```

Seguir el inicio del [README](README.md#inicio-con-oracle-free-local).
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

Si ya usan Google Authenticator, conservar **la misma**
`.secrets/totp/totp.key`: el inicializador incorpora `compose.totp.yaml`
automáticamente cuando existe esa clave. No hace falta volver a enrolar las cuentas.
Si falta una clave previamente montada, la actualización se detiene antes de
recrear servicios; restaurar la original del respaldo, sin generar otra.
El marcador local `.secrets/totp/required` mantiene esa protección tras `down`.
Un montaje desde otra ruta requiere conservar su configuración Compose original;
el script se detiene para no sustituirlo. Ver [operación TOTP](docs/AUTENTICADOR_TOTP.md).

Si hay cambios locales, guardarlos en su propia rama antes de cambiar de rama.
El esquema alternativo se rechaza antes de migrar; no usar `--fake` ni eliminar
volúmenes para saltar esa protección. Ver INTEGRACION.md.

## Trabajar en una mejora

```powershell
git switch main
git pull --ff-only
git switch -c feature/tu-nombre-tarea
# Editar y ejecutar las pruebas indicadas en README.md.
git add archivo_modificado
git commit -m "feat: describir la mejora"
git push -u origin feature/tu-nombre-tarea
```

Abrir un pull request hacia `main`, explicar el cambio y sus pruebas, y solicitar
revisión de otro integrante. No usar push forzado sobre ramas compartidas.
La validación del grupo y de nuam sigue pendiente; las pruebas técnicas no certifican
las fórmulas tributarias ni la preparación para producción.

Los PR y cambios en `main` ejecutan [verificación automática](.github/workflows/verificacion.yml):
Django sin SQL, JavaScript, Compose y el inicializador con Docker simulado en Windows.
Este flujo no usa SQLite, no despliega y no sustituye las pruebas con Oracle/MongoDB
reales ni el QA de Dante. Sus resultados se consultan en la pestaña Actions.

## Usar distintas IA

Todos trabajan sobre el mismo repositorio y las mismas reglas. Pueden usar
distintos modelos o herramientas; no necesitan compartir cuentas ni suscripciones.
Los chats y memorias personales de cada IA permanecen separados.

| Herramienta | Archivo de entrada preparado |
| --- | --- |
| Codex y agentes compatibles | `AGENTS.md` |
| Claude Code | `CLAUDE.md`, que importa las reglas comunes y el contexto |
| Gemini CLI | `GEMINI.md`, con las mismas referencias |
| Cursor | `.cursor/rules/nuam.mdc` |
| GitHub Copilot | `.github/copilot-instructions.md` |
| ChatGPT, Claude, Gemini u otra IA en un chat | Mensaje de inicio de abajo y paquete de contexto |

La lectura automática depende de la versión, el modo y los ajustes de cada
herramienta. Abrir la raíz del proyecto y pedir que lea los archivos. Si no puede
abrirlos, usar el paquete. Los archivos preparan el contexto; no garantizan que
una IA respete las reglas ni sustituyen la revisión del código.

### Mensaje para comenzar una tarea

Copiar y completar este mensaje en cualquiera de las IA:

```text
Trabajamos en el Mantenedor de Calificaciones Tributarias de nuam.
Lee AGENTS.md, README.md y docs/CONTEXTO_COMPARTIDO.md del repositorio.
Inspecciona la rama, los cambios locales y el código relacionado antes de editar.

Mi tarea es: [describir una sola tarea].
Se considera lista cuando: [resultado y comprobaciones esperadas].
Alcance autorizado: [por ejemplo, código y pruebas en mi rama, sin publicar].

Conserva Oracle, MongoDB para informes, los permisos, el corredor de sesión,
los cálculos Decimal y la auditoría transaccional. Pregunta si falta una
decisión de negocio. No inventes fórmulas, resultados de QA ni aprobación de nuam.
Entrega archivos cambiados, pruebas ejecutadas/no ejecutadas y pendientes.
```

### Si la IA solo permite adjuntar archivos

Desde la raíz, con Python y sin instalar dependencias adicionales:

```powershell
python scripts/exportar_contexto_ia.py
```

Adjuntar `.contexto-ia/CONTEXTO_PARA_IA.md` al chat junto con el mensaje anterior.
El paquete incluye únicamente cinco guías del repositorio y el estado Git básico.
No incluye código de la aplicación, `.env`, contraseñas, bases ni conversaciones.
Adjuntar además los archivos de código necesarios o conectar el repositorio.
Revisar siempre lo que se comparte; no adjuntar carpetas privadas completas.

Regenerar el paquete al cambiar de rama o actualizar `main`; una copia antigua
no se actualiza sola. Sus enlaces y rutas corresponden al repositorio original.
Ejecutar sobre un clon de confianza, sin editar las guías mientras se exportan;
el generador no es un aislamiento de seguridad frente a otros procesos locales.
Dos exportaciones simultáneas se bloquean entre sí. Si una ejecución termina de
forma abrupta y queda `.contexto-ia/exportar.lock`, comprobar que ya no haya un
exportador activo antes de borrar ese archivo y volver a ejecutar.
Una IA sin herramientas de ejecución no puede verificar pruebas ni hacer commits:
el integrante debe aplicar y comprobar sus propuestas en su computador.

### Reconocer el aporte de una IA

OpenAI Codex, Claude, Copilot y otras IA son herramientas de apoyo; reconocer
su uso no requiere agregarlas en **Settings → Collaborators**. La autoría y la
responsabilidad del trabajo corresponden a los integrantes del grupo.

En cada PR, indicar qué integrante trabajó con la herramienta, para qué la usó,
qué verificaciones se ejecutaron y qué revisión o prueba sigue pendiente. Para
Codex, por ejemplo: «Mauricio trabajó con OpenAI Codex para implementar el cambio,
preparar pruebas y documentarlo; los resultados y pendientes se detallan en este PR».
Describir solo lo que efectivamente ocurrió; no atribuir a una persona trabajo
ajeno ni presentar propuestas como cambios ya integrados o aprobados.

El registro en el PR puede complementarse con una línea final `Co-Authored-By`
en el commit, cuando corresponda a la herramienta usada. Se conserva el ejemplo
de Claude:

```text
docs: describir el cambio

Co-Authored-By: Claude <noreply@anthropic.com>
```

Desde la terminal:

```powershell
git commit -m "docs: describir el cambio" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```

Claude Code suele agregar esta línea al hacer commits; revisarla antes de confirmar.
Usarla solo si la IA aportó al cambio. El autor del commit sigue siendo el integrante,
que lo revisa, lo prueba y responde por él. En el pull request, indicar en
"Cambio" qué herramienta se usó y para qué. La ausencia de ese trailer en un
commit anterior no demuestra que no hubiera ayuda de IA. Para reconocer el trabajo
histórico con Codex, actualizar documentación o referencias a PR, sin reescribir
commits publicados, cambiar sus autores ni añadir coautorías retroactivas ajenas.
Configurar `git config user.name` y `user.email` con la cuenta propia para que
GitHub asocie el commit a cada integrante.

### Evitar que se pisen los cambios

1. Acordar una tarea por persona y actualizar `main` antes de crear su rama.
2. Dar a su IA una tarea concreta y revisar los cambios antes de confirmarlos.
3. Ejecutar las comprobaciones aplicables del README y de AGENTS.md.
4. Subir la rama y abrir un pull request hacia `main`; la plantilla pide resultados
   y pendientes. Otro integrante revisa antes de integrar.
5. Después de integrar, los demás actualizan con `git pull --ff-only` desde
   `main`, con sus cambios locales ya guardados.

Si trabajan en tareas simultáneas, cada uno usa su clon y su rama. Dos IA no deben
editar a la vez la misma carpeta de trabajo. Si aparecen conflictos, comparar
ambas versiones y resolverlos; no forzar el push ni descartar trabajo ajeno.

Al terminar una sesión, dejar en el PR este traspaso para quien continúe:

```text
Rama y commit:
Tarea y resultado:
Archivos principales:
Pruebas ejecutadas y resultados:
Pruebas que faltan (incluido QA, si aplica):
Decisiones pendientes:
Siguiente paso:
```

Mantener las reglas en AGENTS.md y el estado en docs/CONTEXTO_COMPARTIDO.md.
Los archivos de cada herramienta solo remiten a esas fuentes, para no mantener
cinco versiones distintas de las decisiones del grupo.

Referencias de configuración:
[Codex](https://developers.openai.com/codex/guides/agents-md),
[Claude Code](https://code.claude.com/docs/en/memory),
[Gemini CLI](https://geminicli.com/docs/cli/gemini-md/),
[Cursor](https://cursor.com/docs/context/rules) y
[Copilot](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/add-custom-instructions/add-repository-instructions).
