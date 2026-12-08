# Fase 5: cargas CSV e informes MongoDB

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

## Consistencia prevista

Oracle conserva CARGA con cabecera, hash y totales, además de los datos definitivos
y la auditoría. MongoDB guarda el informe de filas válidas/rechazadas y errores,
mediante `MongoValidationReportRepository`; no se crean CARGA_FILA/CARGA_ERROR.
El informe validado tendrá una huella guardada en Oracle antes de poder confirmarse.

Cada fila usa una transacción Oracle independiente con MERGE por llave, factores,
log y actualización de totales. La versión observada en previsualización protege
contra sobreescrituras concurrentes. El log enlazado a carga/fila permite reconocer
una confirmación ya realizada y recuperar el informe si falla MongoDB después.
No se promete atomicidad entre Oracle y MongoDB. Los estados pendientes/reanudables
deben mostrarse sin presentar como fallido un cambio confirmado en Oracle.

Estado: implementación en curso. La evidencia final y los comandos se incorporarán
después de las pruebas reales; este documento no declara terminada la fase.
