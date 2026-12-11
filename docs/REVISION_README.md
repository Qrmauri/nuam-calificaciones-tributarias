# Revisión del README de nuam

Fecha: 10 de diciembre de 2026. Repositorio: `Qrmauri/nuam-calificaciones-tributarias`.
Código revisado: `main`, commit `23097a3`. Comparación con el desarrollo aprobado
de `feature/administrador-completo`, commit `5e70cee`, y los dos archivos adjuntos.

## Hallazgo principal

Hay dos implementaciones divergentes. Su ancestro común es `37b2f47` (infraestructura
inicial). `main` recibió una implementación nueva en `23097a3`; no contiene las
fases acumuladas de la otra rama. No es solo un README desactualizado.

Corregir el texto puede explicar el estado real, pero recuperar ADMIN completo,
CSV de montos o el trigger exige conciliar código y migraciones. No se deben
copiar instrucciones de una rama sobre la otra ni aplicar sus migraciones al mismo esquema.

## Contradicciones y afirmaciones que deben precisarse

| Prioridad | Afirmación o confusión | Evidencia del código revisado | Corrección documental |
| --- | --- | --- | --- |
| Alta | La portada dice «Base ejecutable de fase 1», pero anuncia el flujo del Sprint 2. | [Rutas principales](../config/urls.py) y [rutas de calificaciones](../calificaciones/urls.py) incluyen modificación, anulación e historial. | Presentar la infraestructura como origen histórico y enumerar el alcance actual de main. |
| Alta | MongoDB aparece guardando informes y, más abajo, como conexión con almacenamiento pendiente. | [InformeCargaRepository](../cargas/repositories/mongo.py) y [previsualizar](../cargas/services.py) ya guardan/leen informes. | Describir persistencia implementada y separar la validación con MongoDB real todavía pendiente. |
| Alta | Se afirma que Oracle es solo externo y no se instala, pero también se documenta Oracle local. | [compose.yaml](../compose.yaml) define el servicio `oracle` con perfil `oracle-local`. | Explicar ambas opciones y cuándo se inicializa el esquema. |
| Alta | «El log es de solo inserción» puede interpretarse como protección de base de datos. | [Modelo del log](../auditoria/models.py) bloquea `save`/`delete` de instancia; [admin](../auditoria/admin.py) bloquea edición. No hay trigger ni QuerySet/manager inmutable en las migraciones de main. | Limitar la garantía a esos caminos de aplicación y declarar pendiente la protección SQL y frente a operaciones masivas del ORM. |
| Alta | «Control optimista con version» puede entenderse aplicable también al CSV. | [aplicar_fila_carga](../calificaciones/services.py) incrementa la versión actual; [confirmar](../cargas/services.py) no compara una versión capturada en la previsualización. | Aclarar que existe comprobación manual, pero no protección entre revisión y confirmación CSV. |
| Media | El README adjunto afirma que el ejemplo del informe ya está en `tests/test_calculo.py`; el de GitHub dice que falta. | El [archivo de main](../tests/test_calculo.py) tiene ocho pruebas y el comentario pendiente. El adjunto añade dos casos; no está integrado. | Mantener separados el archivo adjunto verificado y el estado publicado. |
| Media | Se dice «no hay sustitución por SQLite», pero se describe SQLite en las pruebas. | [Configuración de aplicación](../config/settings.py) usa Oracle; [configuración de pruebas](../tests/settings.py) usa SQLite en memoria. | Distinguir aplicación y pruebas. La suite SQLite no valida Oracle ni reemplaza los acuerdos del proyecto. |
| Media | La salud devuelve `phase:1` aunque hay funciones de otras fases. | [live](../config/views.py) devuelve una constante. | Identificarla como marcador heredado, sin usarla como evidencia del avance. |
| Media | El requisito general de Oracle externo parece obligatorio incluso usando el perfil local. | [Compose](../compose.yaml) permite ambas variantes. | Separar requisitos e instrucciones para cada variante. |
| Media | El encabezado genérico de versiones puede hacer creer que todas las imágenes están fijadas exactamente. | Python/MongoDB tienen digest; Oracle usa `gvenzl/oracle-free:23-slim`. | Declarar pendiente fijar parche/digest de Oracle; no inventar otro tag en el README. |
| Media | «Cambiar AUTH_USER_MODEL obliga a rehacer el esquema» es demasiado absoluto. | El proyecto tiene migraciones propias y dos historias de esquema distintas. | Advertir que cambiarlo requiere un plan de migración; no recomendar borrar bases ni aplicar migraciones incompatibles. |

## Diferencias con los acuerdos de esta conversación

Estas diferencias no se corrigen afirmando que las funciones ya existen en main:

| Acuerdo aprobado e implementado en la rama anterior | Situación en main | Ubicación |
| --- | --- | --- |
| ADMIN gestiona usuarios/corredores y opera dentro de un corredor seleccionado en sesión. | ADMIN tiene log local/global. `/admin/` es el panel técnico y requiere privilegios Django; no existe el selector aprobado. | [cuentas/models.py](../cuentas/models.py), [config/urls.py](../config/urls.py). |
| Corredor operativo tomado explícitamente de sesión. | Los servicios reciben el usuario y derivan `usuario.corredor_id`; no hay contexto seleccionado en sesión para ADMIN. No se acepta un corredor del formulario, pero el mecanismo es distinto. | [calificaciones/services.py](../calificaciones/services.py). |
| CSV de montos y factores. | Solo hay lector de factores. El ingreso manual por montos sí existe; no debe confundirse con carga CSV de montos. | [cargas/csv_factores.py](../cargas/csv_factores.py), [calificaciones/forms.py](../calificaciones/forms.py). |
| F34–F37 vacíos y bloqueados hasta definir reglas. | Se aceptan como opcionales y pueden contener valores. | [catalogo/models.py](../catalogo/models.py), [cargas/csv_factores.py](../cargas/csv_factores.py). |
| Punto decimal, encabezados fijos de desarrollo y límites 1 MiB/500 filas. | Lector con coma o punto, otros encabezados y límites 2 MiB/5.000 filas. | [cargas/csv_factores.py](../cargas/csv_factores.py). |
| MERGE Oracle, comprobación de versión revisada y recuperación por carga/fila. | ORM con selección y guardado; CSV sin versión esperada, recibo único por fila ni recuperación equivalente. | [calificaciones/services.py](../calificaciones/services.py), [cargas/services.py](../cargas/services.py), [auditoria/models.py](../auditoria/models.py). |
| OPERADOR confirma/cancela solo cargas propias; ADMIN puede hacerlo en su contexto. | La carga se busca por corredor, sin exigir que su autor sea el operador actual. ADMIN no tiene CARGAR. | [obtener, confirmar y cancelar](../cargas/services.py). |
| Calificación, factores, log y totales de cada fila en una transacción Oracle. | Calificación/factores/log comparten transacción; los totales se calculan y guardan después del bucle. | [aplicar_fila_carga](../calificaciones/services.py), [confirmar](../cargas/services.py). |
| Evidencia real de Oracle/MongoDB en la rama de fases. | El informe de main declara SQLite y Mongo simulado, con QA real pendiente. Esa evidencia no es transferible entre implementaciones. | [RESULTADOS_PRUEBAS.md](RESULTADOS_PRUEBAS.md), [tests/settings.py](../tests/settings.py). |

Las rutas `/login/`, `/calificaciones/ingresar/`, `/log/` y `/admin/` sí existen en
main. No son errores del README de esta rama, aunque difieren de las rutas de la
implementación anterior. Modificación, anulación e historial también existen en main;
no corresponde marcarlas como pendientes solo porque no estaban en la otra rama.

## Archivo test_calculo.py adjunto

Se ejecutó contra `calculo/servicio.py` de main mediante importación temporal,
sin copiarlo al repositorio ni crear una base. Pasaron sus diez pruebas, incluidas:

- Base de cálculo `368745318`.
- Factores F8 `0.52277431`, F9 `0.17400052`, F11 `0.30322517`,
  F25 `0.19335488` y F30 `0.04294924`.
- Aceptación de la suma F8 + F9 + F11 = `1.00000000`.

Los factores esperados coinciden con los consignados en la sección 6.2 del informe
del grupo. Es una verificación del ejemplo y del código actual, no una aprobación
oficial de fórmulas por nuam. El archivo adjunto no se integró en esta revisión documental.

## Verificación ejecutada en esta revisión

- `git fetch origin --prune`: se obtuvo el main vigente y se comprobó la divergencia.
- `python manage.py test tests.test_calculo --settings=tests.settings --noinput -v 2`:
  ocho pruebas de main aprobadas; el runner omitió la base de datos.
- Archivo adjunto importado temporalmente con DiscoverRunner: diez pruebas aprobadas;
  el runner omitió la base de datos.
- `python scripts/check_compose.py`: configuración válida, sin arrancar servicios.
  El script no comprueba que la imagen Oracle tenga digest.
- Revisión de rutas, permisos, persistencia, migraciones y comandos mediante lectura.

No se ejecutaron la suite SQLite completa, migraciones, seed, arranque Docker ni
pruebas contra bases reales. No se alteraron contenedores, volúmenes, secretos,
cuentas ni archivos adjuntos del usuario.

## Cambios propuestos y siguiente paso

El README corregido describe main, separa las opciones Oracle y los ambientes de
prueba y explicita sus límites. La instalación propuesta usa `-p nuam-main` para
evitar reutilizar los volúmenes del proyecto Compose anterior `nuam-fase1`.

El grupo debe conciliar las dos implementaciones antes de considerar main como
continuación de las fases ya aprobadas. Este cambio documental no fusiona ramas,
no cambia el contrato de negocio y no migra datos. Las diferencias de código de
la tabla anterior quedan pendientes; no se ocultan mediante cambios de redacción.
