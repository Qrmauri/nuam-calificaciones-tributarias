# Mantenedor de Calificaciones Tributarias — nuam

Aplicación de Proyecto Integrado, Analista Programador, INACAP. Esta versión incluye
consulta, ingreso manual, modificación, anulación, historial, auditoría y cargas CSV
de factores sobre la infraestructura inicial de Django, Oracle, MongoDB y Docker Compose.
Referencia funcional: [prototipo del grupo](https://giant-weta-skjd52.my.canva.site/).

## Versión y alcance de este README

Este documento describe el código de `main` revisado el **10 de diciembre de 2026**,
basado en el commit `23097a3`. El registro [FASE_1.md](FASE_1.md) corresponde a la
entrega inicial y no describe por sí solo todas las funciones actuales.

`feature/administrador-completo` contiene otro desarrollo, con ADMIN completo,
selección de corredor y CSV de montos/factores. Sus cambios no están integrados en
esta implementación de `main`: tienen modelos, rutas y migraciones distintos.
Ver la [revisión de diferencias](docs/REVISION_README.md) antes de combinar ramas.

**No ejecutar las migraciones de esta implementación sobre el esquema o volumen
de la otra rama.** Los comandos siguientes usan un proyecto Compose separado,
`nuam-main`, para conservar los contenedores y volúmenes anteriores. Si el puerto
8000 está ocupado, configurar otro `WEB_PORT` y sus orígenes CSRF en el `.env` propio.

## Funciones presentes en main

| Pantalla | Ruta | Acceso de negocio |
| --- | --- | --- |
| Ingreso | `/login/` | Cuentas habilitadas. |
| Consulta con filtros, Buscar y Limpiar | `/calificaciones/` | OPERADOR y REVISION. |
| Ingreso por montos o factores | `/calificaciones/ingresar/` | OPERADOR. |
| Modificación | `/calificaciones/<id>/modificar/` | REVISION. Si el dato es de Bolsa, crea o actualiza una versión local. |
| Anulación lógica | `/calificaciones/<id>/anular/` | REVISION, sobre versiones locales. |
| Historial | `/calificaciones/<id>/historial/` | OPERADOR y REVISION, dentro de su alcance. |
| Registro de cambios | `/log/` | REVISION de su corredor; ADMIN global. |
| Subida y previsualización de CSV de factores | `/cargas/` | OPERADOR. |
| Plantilla CSV | `/cargas/plantilla.csv` | OPERADOR. |
| Administración técnica Django | `/admin/` | Superusuario técnico; no se habilita solo por tener rol ADMIN. |

La matriz está en [cuentas/models.py](cuentas/models.py). En esta rama ADMIN tiene
permisos de log local/global, sin operación tributaria ni selector de corredor.
La cuenta demo `auditor` es ADMIN de negocio, pero no es un superusuario técnico.

El ingreso usa `BackendConBloqueo`: por defecto bloquea una cuenta durante
15 minutos tras cinco intentos fallidos. La sesión está configurada para expirar
tras 30 minutos de inactividad y al cerrar el navegador. Los valores se definen
en `config/settings.py`; esta revisión no cambia esos controles.

El alcance local se deriva del usuario autenticado (`request.user.corredor_id`),
no de un corredor enviado en el formulario. La consulta también muestra los datos
de Bolsa de origen Sistema, compartidos y sin corredor; una versión local vigente
prevalece sobre el dato de Bolsa con la misma llave. Los servicios no modifican la
fuente de Bolsa. Esto difiere del contexto explícito de sesión de la otra rama.

Los servicios agrupan cada cambio de calificación con su `LogOperacion` mediante
`transaction.atomic()`. Las filas CSV tienen transacciones independientes.
La aplicación rechaza editar/borrar logs mediante los métodos del modelo y el
panel administrativo; **esta rama no contiene un trigger Oracle ni un administrador
de consultas que impida `QuerySet.update()`/`delete()`**. La protección a nivel de
base sigue pendiente. No debe presentarse como una garantía de inmutabilidad SQL.

La modificación manual y la anulación comprueban `version`. La carga CSV no conserva
la versión revisada para compararla al confirmar; tampoco utiliza una sentencia
Oracle MERGE: crea o actualiza con el ORM. No se debe atribuir a esta rama la
recuperación por fila ni los controles de la implementación de fases 4/5 de la otra rama.

## Arquitectura y estado de validación

| Parte | Responsabilidad en el código actual |
| --- | --- |
| Django | Monolito con apps `calificaciones`, `calculo`, `cargas`, `auditoria`, `cuentas` y `catalogo`. |
| Oracle | Base configurada para el ORM; almacena usuarios, sesiones, calificaciones, valores, CARGA y auditoría. Puede ser externa o del perfil local. |
| MongoDB | Guarda informes CSV en `informes_carga` mediante `InformeCargaRepository` con PyMongo directo. Reemplaza el detalle previsto como CARGA_FILA/CARGA_ERROR. |
| Compose | Ejecuta web y MongoDB; añade Oracle con `--profile oracle-local`. Publica solo la web en loopback. |

Oracle es la fuente de verdad prevista para la aplicación. La comprobación de esta
implementación con Oracle/MongoDB reales está pendiente en
[docs/RESULTADOS_PRUEBAS.md](docs/RESULTADOS_PRUEBAS.md). Las pruebas reales de otra
rama no validan automáticamente este código ni sus migraciones.

MongoDB y Oracle no publican puertos al host. El driver Oracle usa modo Thin.
La web recibe un usuario MongoDB limitado a su base, sin la contraseña raíz de MongoDB.

## Cálculo y formato CSV

- Cálculo con `Decimal`, ocho decimales y redondeo `ROUND_HALF_UP`.
- Fórmula provisional: monto del factor dividido por la suma de M8–M19; base cero
  rechazada. Factores entre 0 y 1 y suma F8–F19 menor o igual a 1.
- F8–F33 obligatorios; **esta implementación admite valores en F34–F37 como opcionales**.
  No corresponde al bloqueo de F34–F37 acordado para la otra rama.
- Mercados propuestos: `ACC`, `CFI`, `FMU`; nombres del catálogo provisionales,
  editables por el superusuario técnico.
- La secuencia manual es mayor que 10.000; en una carga CSV procede del archivo.
- CSV solo de factores: UTF-8, `;`, fecha DD-MM-AAAA y decimales con coma o punto,
  sin separador de miles. Límite del lector: 2 MiB y 5.000 filas.
- Encabezados: `Ejercicio`, `Mercado`, `Instrumento`, `Fecha`, `Secuencia`,
  `Numero_dividendo`, `Tipo_sociedad`, `Valor_historico`, `Descripcion` y
  `Factor_08`…`Factor_37`. Descargar la plantilla de esta rama; no reutilizar la de la otra implementación.
- La previsualización guarda CARGA y el informe, sin modificar calificaciones.
  Un fallo de MongoDB al guardar el informe revierte la cabecera Oracle.
- Confirmar procesa las filas válidas. Si falla actualizar el informe después,
  los cambios y totales ya confirmados en Oracle se conservan; esta rama no tiene
  una reanudación automática que reconstruya el informe desde sus logs.

La fórmula, homologación, redondeo y contrato CSV requieren validación de nuam.
El ejemplo con base 368.745.318 está en el `test_calculo.py` adjunto a la revisión,
pero sus dos casos adicionales no están integrados en `tests/test_calculo.py` de
`main`. Pasar ese ejemplo no equivale a aprobar tributariamente la fórmula.

## Requisitos y versiones

- Docker Desktop iniciado con contenedores Linux y Docker Compose.
- Python 3.14 para preparar `.env` y ejecutar pruebas nativas con las dependencias instaladas.
- Para Oracle externo: instancia compatible con Django 5.2 y esquema de desarrollo
  propio; no usar SYS/SYSTEM como usuario de la aplicación.
- Internet para descargar imágenes y dependencias al construir el entorno.

`requirements.in` y `requirements.txt` fijan versiones de dependencias. La web se
construye como `nuam-web:0.1.0`; ese tag es heredado y no enumera las funciones.
Python y MongoDB tienen versión y digest. El perfil Oracle usa actualmente
`gvenzl/oracle-free:23-slim`, **sin parche exacto ni digest fijados**; corregirlo en
Compose sigue pendiente, no se resuelve cambiando solo este README.

## Instalación nueva y aislada

Desde esta copia del repositorio, sin reutilizar el `.env` ni los volúmenes de la
otra implementación:

```powershell
python scripts/init_env.py
notepad .env
```

El generador no imprime ni sobrescribe secretos. Crea claves para Django, los dos
usuarios MongoDB y la administración de Oracle. No completa `ORACLE_USER` ni
`ORACLE_PASSWORD`: configurarlos localmente, sin publicarlos.

### Opción A: Oracle local

En el `.env` de esta instalación, configurar `ORACLE_DSN=oracle:1521/FREEPDB1`,
un `ORACLE_USER` de aplicación y su contraseña. Conservar la contraseña
administrativa generada. El contenedor inicializa el esquema al arrancar un
volumen nuevo; editar `.env` después no cambia las claves ya inicializadas.

```powershell
docker compose -p nuam-main --profile oracle-local config --quiet
python scripts/check_compose.py
docker compose -p nuam-main --profile oracle-local up -d --build --wait --wait-timeout 600
docker compose -p nuam-main --profile oracle-local exec web python manage.py check_connections --json
docker compose -p nuam-main --profile oracle-local exec web python manage.py migrate --plan
docker compose -p nuam-main --profile oracle-local exec web python manage.py migrate
```

Oracle necesita recursos adicionales y puede tardar varios minutos en inicializar.
El perfil es de desarrollo; los comandos anteriores no constituyen evidencia de
que esta versión ya haya sido validada con ambas bases reales.

### Opción B: Oracle externo

Configurar `ORACLE_DSN`, `ORACLE_USER` y `ORACLE_PASSWORD` para un esquema nuevo o
una instalación compatible de esta misma implementación. Desde Docker Desktop,
`host.docker.internal` permite alcanzar Oracle en el anfitrión.

```powershell
docker compose -p nuam-main config --quiet
docker compose -p nuam-main up -d --build --wait --wait-timeout 180
docker compose -p nuam-main exec web python manage.py check_connections --json
docker compose -p nuam-main exec web python manage.py migrate --plan
docker compose -p nuam-main exec web python manage.py migrate
```

### Cuentas y datos ficticios

Después de las migraciones, y solo sobre una base nueva de desarrollo:

```powershell
docker compose -p nuam-main exec web python manage.py createsuperuser
docker compose -p nuam-main exec web python manage.py datos_demo --confirmar
```

`createsuperuser` habilita el panel técnico. `datos_demo` crea corredores A/B,
`operador_a`, `revision_a`, `operador_b`, `revision_b`, `auditor` y tres registros
ficticios de Bolsa. **Ese comando sí imprime las contraseñas de las cuentas una
sola vez**; mantener privada su salida. Se niega a repetir usuarios existentes.
Los cambios técnicos de usuarios/corredores del panel no generan el log
administrativo de la otra rama.

## Comprobaciones y pruebas

```powershell
docker compose -p nuam-main ps
Invoke-RestMethod http://127.0.0.1:8000/health/live/
docker compose -p nuam-main exec web python manage.py check_connections --json
```

Usar el puerto de `WEB_PORT` si se cambió. Liveness devuelve
`{"status":"ok","phase":1}`: el número es un marcador heredado de infraestructura,
no una medición de avance ni una prueba de conexión. `check_connections` comprueba
Oracle y MongoDB con sondeos; tampoco valida transacciones ni reglas de negocio.

Para ejecutar únicamente cálculo sin SQL, con las dependencias instaladas:

```powershell
python manage.py test tests.test_calculo --settings=tests.settings --noinput -v 2
```

La suite completa existente se ejecuta con
`python manage.py test tests --settings=tests.settings -v 2`, pero
**`tests/settings.py` usa SQLite en memoria y las cargas simulan MongoDB**.
Eso describe la configuración de esta rama, no una autorización para sustituir
Oracle ni una validación de sus particularidades.

El registro histórico del 9 de diciembre declara 77 pruebas aprobadas en ese
entorno. En esta revisión del 10 de diciembre se ejecutaron ocho pruebas de
cálculo de `main` y diez del archivo adjunto, todas `SimpleTestCase` y sin SQL.
La suite completa y las pruebas con bases reales no se ejecutaron en esta revisión.

La integración Oracle/MongoDB de esta implementación, los bloqueos concurrentes,
el rollback real del log y la recuperación tras interrupciones siguen pendientes.
Los resultados de `feature/administrador-completo` corresponden a otro código.

## Diagnóstico y conservación de datos

```powershell
docker compose -p nuam-main logs --tail 50 web mongo
docker compose -p nuam-main down
```

Los estáticos se recopilan al construir y WhiteNoise los sirve. Los errores no
controlados se registran en la consola. Revisar las trazas localmente y no compartir
salidas con credenciales o datos tributarios. `down` conserva los volúmenes; no usar
`down -v` para una instalación cuyos datos se necesiten.

No compartir `.env`, contraseñas ni datos tributarios reales. Usar
`docker compose ... config --quiet` para verificar sintaxis sin imprimir secretos.
Para detener Oracle local, añadir `--profile oracle-local` al comando `down` del
mismo proyecto Compose.

## Pendientes y diferencias que requieren trabajo de código

- Conciliar `main` con los acuerdos implementados en la otra rama: ADMIN completo,
  contexto explícito de sesión, CSV de montos/factores y F34–F37 bloqueados.
- Integrar y revisar los dos casos de cálculo adjuntos; obtener aprobación de nuam.
- Proteger la auditoría en Oracle y frente a cambios masivos del ORM.
- Revalidar versiones al confirmar CSV, aplicar la estrategia MERGE acordada,
  definir recuperación y comprobar el permiso sobre cargas de otro autor.
- Revisar y probar Oracle/MongoDB reales sobre un esquema aislado de esta versión.
- Fijar la imagen Oracle por versión exacta/digest; definir HTTPS, respaldos,
  restauración, conservación y despliegue de producción.

La revisión documental no modifica modelos, servicios, permisos ni migraciones.

## Referencias técnicas

- [Django 5.2: Oracle](https://docs.djangoproject.com/en/5.2/ref/databases/#oracle-notes).
- [Docker Compose](https://docs.docker.com/compose/intro/compose-application-model).
- [PyMongo](https://www.mongodb.com/docs/drivers/pymongo/).
- [python-oracledb](https://python-oracledb.readthedocs.io/en/latest/user_guide/introduction.html).
