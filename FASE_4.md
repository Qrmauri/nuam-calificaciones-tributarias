# Fase 4: ingreso manual, consulta y auditoría

Registro histórico de esta fase. La unificación 0.6.0 incorpora además modificación,
anulación e historial: consultar [INTEGRACION.md](INTEGRACION.md) y el README para el estado vigente.

Alcance: ingreso por montos o factores, previsualización, confirmación y consulta
del corredor de la sesión. CSV, modificación, anulación y sincronización con Bolsa
quedan para otras fases. ADMIN conserva su permiso de auditoría global; no accede
a las pantallas de calificaciones. REVISION consulta calificaciones y auditoría local.

## Decisiones de desarrollo

El usuario autorizó mercados ACC/CFI/FMU, descripción de 200 caracteres y montos
con hasta 16 enteros y 2 decimales, como configuración pendiente de validar con nuam.
F8–F33 requieren valores explícitos, incluido cero. F34–F37 se muestran pendientes
y su ingreso se bloquea. La homologación provisional leída en Obsidian usa
D = suma(M8…M19) y Fi = Mi / D para F8–F33. Los créditos F20–F33 no aumentan D.
ROUND_HALF_UP a 8 decimales y rechazo estricto de suma F8–F19 > 1 siguen pendientes
de aprobación tributaria. El 7 de diciembre de 2026 el usuario autorizó además
actualizar Obsidian con el avance y los pendientes; se conserva el contenido histórico.

## Contrato de interfaz

La consulta prioriza filtros, instrumento y fecha; la grilla tiene desplazamiento
horizontal para los 30 factores, con las columnas identificadoras fijas. El formulario
separa identificación y valores, con etiquetas completas, errores junto al campo,
foco visible y grupos que se apilan en móvil. Mantiene el encabezado azul oscuro y
las superficies claras del proyecto y del prototipo aportado. Sin dependencias de UI.
La previsualización permite volver a editar o cancelar; solo «Confirmar y guardar»
crea la calificación. Los estados vacíos y los factores pendientes se explican con texto.

## Implementación

- `calificaciones/models.py` y migraciones: `CALIFICACION`, `FACTOR_CALIFICACION`,
  llave única de evento e índice por corredor/ejercicio/mercado. Solo altas locales
  vigentes en esta fase; no existe aún una versión de Bolsa ni estados de anulación.
- `catalogo/factores.py`: conceptos y reglas de desarrollo versionados; no constituye
  un catálogo tributario aprobado ni una pantalla de administración del catálogo.
- `calificaciones/forms.py`: campos de identificación y 26 entradas explícitas;
  valida rangos, precisión y base total antes de guardar. Montos y base admiten
  NUMBER(18,2); factores, 8 decimales. Valor histórico y dividendo: enteros de 10 dígitos.
  La fecha viaja en ISO desde el calendario nativo; su presentación depende del navegador.
- `calificaciones/services.py`: previsualización firmada, ligada a usuario/corredor,
  con vigencia de 30 minutos. La confirmación revalida y recalcula sus datos.
  Una UUID única identifica la confirmación: repetirla devuelve la misma alta y log.
  Crear otra previsualización permite otra alta con una secuencia distinta.
- Secuencia Oracle `CALIFICACION_MANUAL_SEQ`: genera valores > 10000 sin MAX+1.
  Puede dejar saltos tras un rollback; esos saltos no significan pérdida de calificaciones.
  La restricción actual es específica del ingreso manual; la fase CSV deberá ampliarla
  para admitir su propio método y secuencias de archivo.
- Alta, 26 factores y `LogOperacion` usan `transaction.atomic(using="default")`.
  Un fallo del log propaga el error y revierte el alta completa. Oracle es la única
  base de esta operación; no hay dependencia de MongoDB para confirmar.
- `auditoria/models.py`, `services.py` y migraciones: `LOG_OPERACION` contiene
  actor, corredor, calificación, fecha, operación y snapshots antes/después, con
  decimales serializados como texto. ORM y trigger Oracle impiden UPDATE/DELETE.
  Esto no impide a un DBA o al propietario del esquema ejecutar DDL; separar
  propietario, migrador y usuario de aplicación queda para endurecimiento de producción.
- Vistas, rutas y plantillas nuevas en `calificaciones/` y `auditoria/`;
  navegación y estilos ampliados en `cuentas/templates/cuentas/base.html`.
  El detalle del log presenta datos legibles y permite desplegar el registro completo.
  Los factores se presentan con ocho decimales, incluido cero, sin notación científica.
- `config/urls.py`, `config/views.py`, Compose, README y colaboración actualizados.
  Imagen local: `nuam-web:0.4.0`. No se agregaron dependencias ni credenciales.

## Probar en este equipo

La aplicación ya quedó levantada y migrada. Abrir
<http://127.0.0.1:18000/cuenta/ingresar/> con las cuentas existentes del archivo
privado `.secrets/usuarios-desarrollo.json`. No repetir `seed` ni compartir ese archivo.
El puerto en otro computador depende de su `WEB_PORT`.

Desde la carpeta del repositorio:

```powershell
# Tras descargar esta rama sobre un entorno local ya preparado:
.\scripts\oracle_local.ps1 up
.\scripts\oracle_local.ps1 migrate
.\scripts\oracle_local.ps1 check
.\scripts\oracle_local.ps1 test

# Pruebas sin SQL real; requiere instalar requirements.txt en el Python elegido:
python manage.py test tests --settings=tests.settings --noinput
python scripts/check_compose.py --oracle-local
```

Para un equipo nuevo seguir primero [ORACLE_LOCAL.md](ORACLE_LOCAL.md).
No borrar volúmenes para actualizar la aplicación. Las migraciones incluyen DDL
Oracle, que no tiene rollback transaccional general; revisar `migrate --plan` y
aplicar en un esquema de desarrollo autorizado. Ya se revisó el plan y se aplicó
correctamente en la instancia aislada de este proyecto.

### Recorrido de revisión con el grupo

1. `operador_a`: abrir **Ingreso manual**, completar identificación y F8=60,
   F9=40, F25=20 y los demás F8–F33 en 0. Revisar base=100, factores 0.60000000,
   0.40000000 y 0.20000000. Volver a editar o cancelar no crea calificación.
2. Confirmar y consultar el detalle. Comprobar búsqueda por mercado, ejercicio
   e instrumento. El modo directo permite ingresar los factores sin inventar montos.
3. `operador_b`: comprobar que no ve los registros del corredor A.
4. `revision_a`: consultar calificaciones y auditoría de A; no puede dar altas.
5. `auditor`: consultar auditoría de ambos corredores; no tiene acceso al ingreso
   ni a la consulta de calificaciones según la política actual.

Quedaron dos datos ficticios para demostración, `DEMO-F4-A` y `DEMO-F4-B`, con
sus logs. Pertenecen solo a esta instancia de desarrollo y no viajan en Git/ZIP.

## Evidencia de verificación — 2026-12-07

- **Ejecutado:** 82 pruebas sin SQL en `tests`, incluidas validaciones numéricas,
  ejemplo de Obsidian y renderizado del modo de ingreso y ceros a ocho decimales.
- **Ejecutado:** 25 pruebas contra Oracle real en un esquema temporal separado:
  cuentas, altas, vista previa sin escritura, restricciones, fallo real de FK al
  insertar el log con rollback de calificación/factores, repetición sin duplicados,
  aislamiento, permisos, CSRF, tokens alterados/vencidos, y bloqueo SQL de UPDATE/DELETE del log.
- **Ejecutado:** migraciones en `NUAM_APP`, comprobación de Oracle/MongoDB y
  autenticación HTTP de las cinco cuentas existentes sin revelar sus credenciales.
- **Ejecutado:** navegador real con datos ficticios; ingreso, edición de previa,
  confirmación repetida, texto `O'Connor <QA>` escapado, alcance de roles y revisión
  a 320, 768, 1024 y 1440 píxeles, sin desborde de página. La grilla conserva su scroll.
- **Pendiente:** aprobación tributaria de nuam, revisión del grupo, pruebas de carga
  concurrente y recuperación ante caída de red durante COMMIT. La idempotencia permite
  reintentar la misma confirmación; no se afirma que esos escenarios estén certificados.

## Pendientes y límites

CSV e informes de MongoDB, modificación/anulación con historial, datos de Bolsa,
F34–F37, otros certificados/años con homologaciones propias, administración del catálogo,
políticas de conservación, respaldo/restauración, HTTPS y permisos mínimos de producción.
No se adelantó su implementación. La posible ampliación de ADMIN sigue pendiente del grupo.
La auditoría de esta fase contiene solo altas manuales; no registra aún cambios de cuentas.

## Glosario para estudiar y exponer

| Concepto | Explicación en este proyecto |
| --- | --- |
| Calificación | Identificación de un pago y los factores tributarios que lo describen. |
| Base de cálculo | Suma de M8–M19; denominador provisional para calcular F8–F33. |
| Decimal | Representación decimal exacta; evita usar aproximaciones de tipo float. |
| ROUND_HALF_UP | Regla provisional de redondeo: en un empate, redondea hacia arriba para estos valores no negativos. |
| Previsualización | Revisión de los valores antes de crear la calificación definitiva. |
| Firma | Detecta cambios sobre los datos revisados. No los cifra ni sustituye permisos. |
| Transacción atómica | Oracle confirma calificación, factores y log juntos, o los revierte juntos. |
| Rollback | Deshacer las escrituras de una transacción que no pudo completarse. |
| Auditoría | Evidencia de quién hizo qué, cuándo y con qué valores. |
| Solo inserción | El log admite nuevos registros, sin sobrescribir o borrar los existentes mediante DML. |
| Trigger | Regla ejecutada por Oracle que rechaza UPDATE/DELETE del log. |
| Secuencia | Generador de números de Oracle; asigna un identificador manual sin competir por MAX+1. |
| Idempotencia | Repetir la misma confirmación produce una sola alta y un solo log. |
| Aislamiento por corredor | Las consultas locales se limitan al corredor validado en la sesión. |
| Migración | Cambio versionado de tablas, índices o reglas de la base. |
| Snapshot | Copia de los valores al momento de la operación; permite explicar el cambio después. |
| Prueba de integración | Comprueba el comportamiento con Oracle real, además del código de Python. |

Referencia técnica de atomicidad: [Django 5.2 — transacciones](https://docs.djangoproject.com/en/5.2/topics/db/transactions/).
La firma se implementa con [Django — cryptographic signing](https://docs.djangoproject.com/en/5.2/topics/signing/).
