# Mantenedor de Calificaciones Tributarias — nuam

Base ejecutable de la **fase 1** para Proyecto Integrado, Analista Programador, INACAP.
Referencia funcional: [prototipo del grupo](https://giant-weta-skjd52.my.canva.site/).

## Alcance actual

Fase 1 dejó la infraestructura (Django, Docker Compose, Oracle, MongoDB). Sobre ella
está construido el flujo principal del Sprint 2 según el informe de la Evaluación 2:

| Pantalla | Ruta | Roles | Historias |
| --- | --- | --- | --- |
| Ingreso | `/login/` | todos | sección 5.3 |
| Consulta con filtros, Buscar y Limpiar | `/calificaciones/` | OPERADOR, REVISION | HU01, HU10 |
| Ingresar por montos (Calcular) o factores | `/calificaciones/ingresar/` | OPERADOR | HU02–HU04, HU12 |
| Modificar (crea versión local si es de Bolsa) | `/calificaciones/<id>/modificar/` | REVISION | HU05 |
| Anular (sin borrado físico) | `/calificaciones/<id>/anular/` | REVISION | HU06 |
| Historial de un registro | `/calificaciones/<id>/historial/` | OPERADOR, REVISION | HU13 esc. 2 |
| Registro de cambios | `/log/` | REVISION (su corredor), ADMIN (todos) | HU11 |
| Carga masiva de factores (CSV) con previsualización | `/cargas/` | OPERADOR | HU07, HU09 |
| Administración técnica | `/admin/` | superusuario | corredores, usuarios, factores |

Reglas implementadas: el corredor sale siempre de la sesión; un corredor no ve ni
altera datos de otro (respuesta 404 y aviso en el log `nuam.seguridad`); cada cambio
y su `LogOperacion` se confirman en la misma transacción; el log es de solo inserción;
las filas de Bolsa no se modifican; control optimista con `version`; aritmética
`Decimal` a 8 decimales; suma de F8–F19 ≤ 1; secuencia manual > 10.000.

**MongoDB (base no relacional):** guarda el informe de validación de cada carga
(colección `informes_carga`: filas, errores por campo y resultado), que reemplaza a
CARGA_FILA/CARGA_ERROR. Oracle conserva la cabecera CARGA con totales y hash. Cada
lectura filtra por corredor además del id. Si MongoDB no responde, la carga no se
crea y el usuario ve un mensaje genérico.

**Seguridad de ingreso:** bloqueo de 15 minutos tras 5 intentos fallidos
(`LOGIN_MAX_INTENTOS`, `LOGIN_BLOQUEO_MINUTOS`), sesión de 30 minutos.

**Todavía no existe:** carga de montos DJ1948 (HU08) y la consulta por ejercicio
separada de HU13 (se usa el filtro Período). Resultados del plan de pruebas en
[docs/RESULTADOS_PRUEBAS.md](docs/RESULTADOS_PRUEBAS.md).

**Supuestos que el grupo debe confirmar** (están marcados en el código):

- Fórmula de RN01: `factor = monto / suma de montos 8 a 19`, redondeo `ROUND_HALF_UP`
  (`calculo/servicio.py`). Falta probarla con el ejemplo del Informe de Diagnóstico
  (base 368.745.318) en `tests/test_calculo.py`.
- Factores 34 a 37 opcionales y el resto obligatorios (tomado de PF-01).
- Códigos de mercado `ACC`, `CFI`, `FMU`.
- Nombres de los factores: provisionales; se editan en `/admin/` con la homologación del HDU.
- Matriz de permisos de la sección 5.1 (D05 pendiente) en `cuentas/models.py`.

### Primer uso

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py datos_demo --confirmar
```

`datos_demo` crea los corredores A y B, cinco usuarios (`operador_a`, `revision_a`,
`operador_b`, `revision_b`, `auditor`) y tres calificaciones ficticias de Bolsa.
Imprime las contraseñas una sola vez. No usarlo con datos reales.

## Arquitectura y decisiones

| Parte | Responsabilidad |
| --- | --- |
| Django | Monolito con apps `calificaciones`, `calculo`, `cargas`, `auditoria`, `cuentas`, `catalogo`. |
| Oracle externo | Única base del ORM; será la fuente de verdad de usuarios, calificaciones, factores, cabecera CARGA y auditoría. |
| MongoDB | Conexión preparada para informes de validación; almacenamiento y consultas de informes todavía pendientes. |
| Compose | Ejecuta Django y MongoDB; publica solo la aplicación en `127.0.0.1:8000`. |

Oracle se configura como servicio externo porque el grupo no proporcionó una instancia
ni credenciales. No se instala Oracle ni se crea automáticamente un esquema. Esto evita
elegir una distribución de Oracle sin acuerdo del grupo. No hay sustitución por SQLite.

MongoDB está en una red interna y no publica puertos al host. Django está además
en una red con salida para conectarse al Oracle configurado. La aplicación usa un usuario
MongoDB `readWrite` limitado a su base; no recibe las credenciales del administrador.
El driver Oracle funciona en modo Thin, sin instalar Oracle Instant Client.

Las versiones directas están en `requirements.in`; `requirements.txt` fija también
las dependencias transitivas. Las imágenes de Python y MongoDB incluyen versión y digest.
La imagen de aplicación se construye localmente como `nuam-web:0.1.0`.

## Requisitos

- Docker Desktop iniciado con motor de contenedores **Linux** y Docker Compose.
- Python 3.14 para generar `.env` y, opcionalmente, ejecutar las pruebas nativas.
- Acceso a una instancia Oracle 19c o superior compatible con Django 5.2, con un
  esquema de desarrollo y su usuario asignados. No usar cuentas SYS/SYSTEM.
- Acceso a Internet para descargar las imágenes y dependencias durante la construcción.

No hace falta instalar Python en el host si se prepara `.env` manualmente con secretos
aleatorios propios. El script incluido es el procedimiento recomendado.

## Inicio en PowerShell

Ejecutar estos comandos desde la carpeta que contiene este README:

```powershell
python scripts/init_env.py
notepad .env
```

El generador crea secretos diferentes para Django y ambos usuarios MongoDB. No imprime
los valores y se niega a sobrescribir `.env`. Completar localmente:

- `ORACLE_DSN`: `host:puerto/nombre_servicio` indicado por quien administra Oracle.
- `ORACLE_USER`: usuario del esquema de desarrollo.
- `ORACLE_PASSWORD`: contraseña de ese usuario.

### Oracle local opcional

Si el grupo aún no tiene una instancia Oracle, Compose puede levantar Oracle Free
(imagen `gvenzl/oracle-free:23-slim`) solo en la red interna, sin publicar puertos.
En `.env` usar `ORACLE_DSN=oracle:1521/FREEPDB1` y elegir `ORACLE_USER` y
`ORACLE_PASSWORD` (máximo 30 caracteres, solo letras y números): el esquema se crea
con esas credenciales al iniciar un volumen nuevo. Necesita unos 2 GB de RAM en Docker
y tarda varios minutos la primera vez.

```powershell
docker compose --profile oracle-local up -d --build --wait --wait-timeout 600
docker compose exec web python manage.py check_connections --database oracle
```

Si `.env` se generó antes de este cambio, agregar a mano
`ORACLE_ADMIN_PASSWORD=` con un valor de hasta 30 letras y números que empiece con letra.

Desde Docker Desktop, `host.docker.internal` permite alcanzar un Oracle que ya esté
instalado en el equipo anfitrión. Si Oracle está en otro servidor, utilizar su nombre
o IP autorizada. El puerto 1521 de ese servicio externo debe ser accesible desde Docker;
Compose no publica ni modifica el puerto de Oracle.

Los demás valores predeterminados sirven para la instalación local. Si se cambia
`WEB_PORT`, ajustar también los puertos de `DJANGO_CSRF_TRUSTED_ORIGINS`.
Mantener iguales `MONGO_DATABASE`, `MONGO_APP_USER` y sus contraseñas tras inicializar
el volumen, salvo que se realice una rotación explícita en MongoDB.

```powershell
docker compose config --quiet
python scripts/check_compose.py
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health/live/
docker compose exec web python manage.py check_connections --database mongo
docker compose exec web python manage.py check_connections --database oracle
```

La ruta de salud devuelve `{"status":"ok","phase":1}`. **Solo comprueba Django**:
no representa que Oracle esté disponible ni que las funciones tributarias existan.
El arranque permite comprobar Django y MongoDB aunque todavía no se haya configurado
Oracle. `check_connections` informará `not_configured` para Oracle en ese caso.

Para verificar ambos servicios y obtener salida apta para registro:

```powershell
docker compose exec web python manage.py check_connections --json
```

Resultados posibles: `ok`, `not_configured`, `unavailable`. Si cualquiera falla, el
comando termina con código distinto de cero. No imprime contraseñas, DSN ni excepciones
del driver. Realiza solo `SELECT 1 FROM DUAL` y `ping`, sin escrituras.

## Pruebas de fase 1

Dentro del contenedor:

```powershell
docker compose exec web python manage.py check
docker compose exec web python manage.py test tests --settings=tests.settings -v 2
```

O usando únicamente Python, sin Docker ni conexiones reales:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe manage.py check --settings=tests.settings
.\.venv\Scripts\python.exe manage.py test tests --settings=tests.settings -v 2
```

Las pruebas de configuración son `SimpleTestCase`; las de servicios y pantallas usan
SQLite en memoria, así que no prueban particularidades de Oracle. Verifican
la ruta de salud, configuración estricta, cierre de conexiones, errores de sondeos,
ausencia de detalles sensibles y generación de secretos sin sobrescritura.
Las conexiones simuladas **no sustituyen** las comprobaciones reales anteriores.
`python scripts/check_compose.py` puede ejecutarse con Docker CLI instalado aunque el
motor no esté iniciado; valida la configuración usando secretos efímeros en memoria.

Para comprobar persistencia en un entorno de desarrollo, usar un documento ficticio
con identificador propio mediante el comando de infraestructura siguiente. No es una
función de negocio y no debe utilizar datos tributarios:

```powershell
docker compose exec -T mongo mongosh --quiet --eval 'const d=db.getSiblingDB(process.env.MONGO_INITDB_DATABASE); d.auth(process.env.MONGO_APP_USER,process.env.MONGO_APP_PASSWORD); d.fase1_sondeo.updateOne({_id:"persistencia-fase1"},{$set:{tipo:"dato-ficticio"}},{upsert:true}); print(d.fase1_sondeo.countDocuments({_id:"persistencia-fase1"}));'
docker compose restart mongo
docker compose exec web python manage.py check_connections --database mongo
docker compose exec -T mongo mongosh --quiet --eval 'const d=db.getSiblingDB(process.env.MONGO_INITDB_DATABASE); d.auth(process.env.MONGO_APP_USER,process.env.MONGO_APP_PASSWORD); print(d.fase1_sondeo.countDocuments({_id:"persistencia-fase1"}));'
```

Se espera `1` antes y después del reinicio. Esperar que MongoDB esté saludable si el
sondeo se ejecuta inmediatamente después de reiniciar. Los volúmenes proporcionan
persistencia, pero no sustituyen respaldos.

## Migraciones de Django

Una vez comprobada la conexión Oracle y con autorización sobre un **esquema de desarrollo**:

```powershell
docker compose exec web python manage.py migrate --plan
docker compose exec web python manage.py migrate
```

El usuario del sistema es `cuentas.Usuario` (`AUTH_USER_MODEL`), con `rol`
(OPERADOR, REVISION, ADMIN) y `corredor`. Solo ADMIN puede no tener corredor; la base
lo garantiza con una restricción. Se definió antes del primer `migrate` a propósito:
cambiar el modelo de usuario después obliga a rehacer el esquema. Además de las
migraciones de Django existe `cuentas/0001_initial` (Corredor y Usuario). El arranque no ejecuta migraciones automáticamente.
Los privilegios requeridos para migrar deben acordarse con el administrador de Oracle.

## Detener y diagnosticar

```powershell
docker compose logs --tail 50 web mongo
docker compose down
```

Los errores no controlados (HTTP 500) se escriben en la consola del contenedor
aunque `DEBUG=false`; el nivel se ajusta con `DJANGO_LOG_LEVEL` (por defecto `INFO`).
Los archivos estáticos se reúnen con `collectstatic` al construir la imagen y los
sirve WhiteNoise, sin servidor web adicional.

`down` conserva los volúmenes. No usar `down -v` si se necesitan los datos.
Los scripts de inicialización de MongoDB solo se ejecutan con un volumen nuevo;
editar `.env` no cambia las contraseñas de una base ya inicializada.
Si `docker version` no muestra servidor o no existe el pipe de Docker Desktop,
abrir Docker Desktop y esperar a que el motor Linux esté iniciado. Si informa que
falta WSL/virtualización o requiere instalación, resolverlo antes de levantar Compose.

`.env` se excluye de Git, del contexto Docker y del ZIP entregable. El contenedor web
solo recibe sus variables necesarias; no recibe `MONGO_ROOT_PASSWORD`.
No compartir la salida completa de `docker compose config`, ya que expande secretos;
utilizar `config --quiet` para comprobar sintaxis.

Esta configuración está destinada al trabajo local del grupo. HTTPS, respaldos,
monitoreo, despliegue remoto y endurecimiento de producción se definen en otra fase.

## Reglas que deben respetar las siguientes fases

- El corredor se obtiene siempre de la sesión autenticada, nunca de parámetros enviados.
- Los roles serán OPERADOR, REVISION y ADMIN; falta resolver permisos de actualización CSV.
- Calificación y LogOperacion se confirman en una misma transacción Oracle; si falla
  la auditoría, se revierte también la modificación. El log será de solo inserción.
- Cada fila confirmada de una carga tendrá su propia transacción Oracle.
- Oracle conserva CARGA, totales y hash; MongoDB reemplazará el detalle diseñado como
  CARGA_FILA/CARGA_ERROR. No habrá una transacción compartida entre ambas bases.
- Los informes requerirán filtro obligatorio por corredor, tratamiento de fallos de
  MongoDB, límites de tamaño y conversión decimal sin usar `float`.
- Las reglas de redondeo, factores obligatorios, reintentos y estados deben validarse
  antes de programar cargas. Esta fase no decide esas reglas.

## Glosario breve

| Término | Explicación para la exposición |
| --- | --- |
| Imagen | Plantilla versionada para ejecutar un servicio. |
| Contenedor | Instancia en ejecución de una imagen. |
| Compose | Define cómo arrancan y se conectan los servicios. |
| Volumen | Almacenamiento que persiste al recrear contenedores. |
| DSN | Dirección y nombre de servicio para conectarse a Oracle. |
| Repositorio | Clase que concentra el acceso a una fuente de datos. |
| Liveness | Señal de que el proceso web responde. |
| Fuente de verdad | Almacenamiento definitivo que prevalece ante discrepancias. |

## Referencias técnicas

- [Django 5.2: Oracle](https://docs.djangoproject.com/en/5.2/ref/databases/#oracle-notes).
- [Docker Compose: modelo de aplicación](https://docs.docker.com/compose/intro/compose-application-model).
- [PyMongo: compatibilidad](https://www.mongodb.com/docs/drivers/compatibility/?driver-language=python&python-driver-framework=pymongo).
- [python-oracledb](https://python-oracledb.readthedocs.io/en/latest/user_guide/introduction.html).
