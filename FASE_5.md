# Fase 5: cargas CSV e informes MongoDB

Registro de la entrega original. La versión unificada 0.6.0 mantiene ambos formatos
y amplía las operaciones según [INTEGRACION.md](INTEGRACION.md). Instalación, permisos
y evidencia vigentes: [README.md](README.md) y [resultados](docs/RESULTADOS_PRUEBAS.md).

Actualización posterior de permisos: [ADMINISTRACION.md](ADMINISTRACION.md) describe
la ampliación autorizada de ADMIN. Las referencias de esta guía a ADMIN limitado a
auditoría documentan la entrega inicial de fase 5 y quedan reemplazadas por esa matriz.

## Alcance autorizado — 2026-12-08

CSV de montos y factores; UTF-8 (BOM opcional), separador `;`, punto decimal,
fecha DD-MM-AAAA y encabezados fijos descargables. F8–F33 explícitos y F34–F37
vacíos/bloqueados. OPERADOR puede crear y actualizar por CSV registros de su propio
corredor; rechazar si cambiaron desde la previsualización. Configuración de desarrollo
pendiente de validar con nuam. ADMIN conserva auditoría global.

La implementación se divide en lector/validación, persistencia y pantallas con pruebas.
No incluye modificación manual, anulación, versiones de Bolsa ni nuevos factores.

## Contrato de archivos

Máximo técnico: 1 MiB y 500 filas. Encabezados exactos y en orden:
`ejercicio;mercado;instrumento;fecha_pago;secuencia;numero_dividendo;tipo_sociedad;valor_historico;descripcion;acogido_isfut;factor_actualizacion`
seguidos de `m8`…`m37` o `f8`…`f37`, según el formato.
No hay columna corredor: procede exclusivamente de sesión.
Tipo de sociedad A/C según el diccionario propuesto en el informe; ISFUT 0/1.
La secuencia procede del CSV (0 a 9999999999), sin la regla manual >10000.
Dividendo y factor de actualización vacíos mantienen el valor por defecto 0.
Los tipos, mercados, montos, factores y redondeo reutilizan las reglas de fase 4.

El primer registro válido de una llave se admite y los siguientes se rechazan.
Una fila inválida no reserva la llave. Errores estructurales del archivo completo
(encabezados, codificación, comillas inválidas o exceso de límites) impiden crear una
previsualización. No se intenta adivinar ni convertir otro formato.

## Consistencia implementada

Oracle conserva CARGA con cabecera, hash y totales, además de los datos definitivos
y la auditoría. MongoDB guarda el informe de filas válidas/rechazadas y errores,
mediante `MongoValidationReportRepository`; no se crean CARGA_FILA/CARGA_ERROR.
El informe validado tiene una huella guardada en Oracle antes de poder confirmarse.

Cada fila usa una transacción Oracle independiente con MERGE por llave, factores,
log y actualización de totales. La versión observada en previsualización protege
contra sobreescrituras concurrentes. El log enlazado a carga/fila permite reconocer
una confirmación ya realizada y recuperar el informe si falla MongoDB después.
No se promete atomicidad entre Oracle y MongoDB. Los estados pendientes/reanudables
se muestran sin presentar como fallido un cambio confirmado en Oracle.

```mermaid
sequenceDiagram
    actor Operador
    participant Django
    participant Oracle
    participant MongoDB
    Operador->>Django: Subir CSV
    Django->>Oracle: Crear CARGA, hashes y totales de validación
    Django->>MongoDB: Guardar informe de filas y errores
    Django-->>Operador: Previsualización
    Operador->>Django: Confirmar filas válidas
    loop Cada fila válida
        Django->>Oracle: Transacción: MERGE + factores + log + totales
        Oracle-->>Django: Commit o rollback
        Django->>MongoDB: Registrar resultado de la fila
    end
    Django-->>Operador: Totales y resultados
```

## Permisos y protección de cambios

- OPERADOR sube archivos y crea/actualiza datos locales por CSV. Solo el autor de una
  carga puede confirmarla o cancelarla, como la previsualización manual ligada al usuario.
  Otro operador del corredor puede consultar ese informe y preparar una carga propia.
- REVISION consulta informes/calificaciones/auditoría de su corredor; no confirma CSV.
- ADMIN conserva auditoría global, con referencia común a carga/fila, sin pantalla de cargas.
- Ninguna columna ni parámetro permite elegir corredor o actor. Cada consulta de MongoDB
  incluye el corredor validado desde la sesión; los filtros no se construyen desde el CSV.
- Una versión se captura al previsualizar. Si la llave apareció, desapareció o cambió
  de versión, se rechaza esa fila; no se actualiza una versión que el usuario no revisó.
- El MERGE usa parámetros, conservando la llave natural. Se guarda canal ARCHIVO y
  modalidad MONTOS/FACTORES por separado; origen sigue siendo CORREDOR.
- El log guarda valores anteriores/nuevos y su referencia a CARGA/fila. Su llave única
  evita repetir una fila de la misma confirmación. El trigger de inmutabilidad sigue activo.

## Errores, repetición y recuperación

Si MongoDB falla al preparar la carga, la cabecera queda ERROR_INFORME y no puede
confirmarse. Si falla después de un commit Oracle, la carga queda PAUSADA y conserva
las filas confirmadas. Reanudar consulta primero sus logs, recupera el resultado y
procesa solo lo pendiente. La huella del informe debe coincidir con Oracle para continuar.

Un bloqueo temporal de 120 segundos impide tomar una carga ya en proceso. Se renueva
por fila; una interrupción sin cierre permite reanudar después del vencimiento. No se
necesita Celery ni otro servicio para este alcance: la confirmación es síncrona y acotada.
Si hay un fallo conocido de una fila, se revierte junto con su log y continúan las demás.
Una fila ya registrada como rechazada se corrige mediante otra subida, no editando el informe.

Repetir la misma confirmación no genera otra alta/log. Subir de nuevo el mismo archivo
crea una revisión nueva, muestra una advertencia por hash y puede producir actualizaciones
por llave con nuevos logs; no duplica calificaciones. Son dos operaciones distintas.

En COMPLETADA: `leídas = creadas + actualizadas + rechazadas`. Durante el proceso se
incluyen pendientes de cierre; en CANCELADA se distinguen las válidas canceladas de los
rechazos originales. Cancelar solo se permite antes de iniciar la confirmación.

La recuperación resuelve fallos transitorios entre escrituras, no la pérdida de una base
o volumen: restaurar informes y rechazos exige respaldar MongoDB. El CSV binario original
no se conserva; quedan su hash, nombre y datos leídos. Retención y almacenamiento del original
requieren una decisión posterior. Los textos se escapan en HTML y los rechazos descargados
neutralizan los prefijos comunes de fórmulas de hojas de cálculo.

## Archivos creados o modificados

| Área | Archivos principales |
| --- | --- |
| Formato y validación | `cargas/csv_format.py`, `forms.py`, `validation.py`. |
| Contexto y confirmación | `cargas/access.py`, `processing.py`, `oracle.py`. |
| Oracle y MongoDB | `cargas/models.py`, `repositories/mongo.py`, migración inicial de CARGA. |
| Calificaciones | Modelos/migraciones: canal, tipo de sociedad, versión, última carga y secuencia según canal; `snapshots.py` y servicio manual reutilizan el snapshot. |
| Auditoría | Modelos/servicios/migraciones: FK de carga, fila, operaciones CSV y unicidad por carga/fila; vistas/plantillas con antes/después legible. |
| Interfaz | `cargas/views.py`, `urls.py`, cinco plantillas; navegación y detalles de calificaciones actualizados. |
| Entorno | Compose usa `nuam-web:0.5.0`; runner de integración recibe credenciales MongoDB de aplicación. Sin dependencias nuevas ni puertos de bases publicados. |
| Pruebas y documentación | Nuevas suites CSV, MongoDB, cargas, HTTP y transacciones; README, colaboración y esta guía. |

No se crearon tablas Oracle de detalle CARGA_FILA ni CARGA_ERROR; eran parte del
diseño propuesto, no tablas existentes del repositorio. El detalle se implementa en MongoDB.

## Comandos para probar

Desde la carpeta del repositorio, con Docker Desktop Linux iniciado y los archivos
locales de entorno ya preparados según [ORACLE_LOCAL.md](ORACLE_LOCAL.md):

```powershell
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 test
python manage.py test tests --settings=tests.settings --noinput
python scripts/check_compose.py --oracle-local
```

El comando Python necesita requirements.txt instalado en ese intérprete. El runner
`test` usa Oracle temporal y MongoDB real local, con limpieza únicamente de UUID de prueba.
No repetir seed ni regenerar las contraseñas existentes al actualizar.
En este equipo la aplicación está en <http://127.0.0.1:18000/cuenta/ingresar/>;
en otro equipo el puerto depende de WEB_PORT. Entrar como operador y abrir **Cargas CSV**.
Descargar una plantilla, completar F8=0.6, F9=0.4, F25=0.2, demás F8–F33=0 y
F34–F37 vacíos. Para montos usar M8=60, M9=40 y M25=20 con el resto activo en 0.
No añadir columnas de corredor. Revisar cada fila antes de confirmar.

## Evidencia ejecutada — 2026-12-08

- **97 pruebas sin SQL:** formato estricto, límites, UTF-8/BOM, comillas, fechas,
  duplicados, cálculo compartido, precisión, bloqueos F34–F37, descarga segura y
  consultas MongoDB con corredor de sesión; además de las pruebas anteriores.
- **51 pruebas de integración:** Oracle Free y MongoDB reales, incluyendo CRUD de
  informes, MERGE, totales, fila fallida sin perder las otras, FK de log que falla
  en COMMIT real, dos conexiones sobre la misma carga y dos cargas competidoras
  revisadas en la misma versión. Se conserva una actualización y se rechaza la otra.
- Fallo simulado de MongoDB después de commit: reanudación sin repetir calificaciones
  ni logs; informe alterado bloqueado por hash; pruebas HTTP de CSRF, roles y descargas.
- Migraciones aplicadas al esquema local conservando cinco cuentas, dos calificaciones
  y dos logs previos. Nuevas demostraciones CSV son ficticias y no se publican en Git/ZIP.
- Navegador real: factores y montos, creación, actualización, repetición, conflicto,
  cancelación, rechazos, antes/después y aislamiento. Revisión a 320/768/1024/1440 px.

No se certificaron carga sostenida, desconexión real de red durante COMMIT, recuperación
desde respaldo ni producción. El caso de COMMIT fallido se probó con una FK diferida real;
el fallo de MongoDB se inyectó en código usando ambas bases reales para los demás pasos.

## Glosario para estudiar y exponer

| Término | Significado en esta fase |
| --- | --- |
| UTF-8 | Codificación que permite conservar tildes y otros caracteres. |
| BOM | Marca opcional al principio del archivo; el lector admite CSV con o sin ella. |
| Encabezados | Nombres de columnas que definen qué representa cada celda. |
| Validación por fila | Identifica errores de una fila sin descartar las demás válidas. |
| MERGE | Sentencia Oracle que inserta una llave nueva o actualiza la existente. |
| Control optimista | Comprueba que la versión revisada siga vigente antes de cambiarla. |
| SHA-256 | Huella del archivo o informe que permite detectar diferencias en su contenido. |
| CARGA | Cabecera Oracle que agrupa un archivo, sus hashes, estado y totales. |
| Informe de validación | Documento MongoDB con datos leídos, filas aceptadas/rechazadas y errores. |
| Reanudación | Continúa una carga interrumpida reconociendo primero sus filas confirmadas. |
| Idempotencia por fila | La misma carga/fila no vuelve a producir otro cambio ni otro log. |
| Bloqueo temporal | Reserva una carga durante su procesamiento para evitar dos ejecuciones simultáneas. |
| Atomicidad por fila | Calificación, factores, auditoría y totales de esa fila se confirman juntos en Oracle. |
| Consistencia entre bases | Oracle conserva lo definitivo y MongoDB refleja los resultados; no comparten un commit. |

## Pendientes

Validación de nuam del formato, homologación y redondeo; F34–F37; modificación manual,
anulación e integración con Bolsa; políticas
de retención, respaldos/restauración, trabajo asíncrono para cargas mayores, HTTPS y
separación de propietario/migrador/usuario de aplicación en producción.

Referencias técnicas: [Oracle MERGE](https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/MERGE.html),
[Django atomic](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) y
[PyMongo update](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/update/).
