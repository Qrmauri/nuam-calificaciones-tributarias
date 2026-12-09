# Resultados del plan de pruebas (criterios 3.1.5 y 3.1.6)

Compara los casos del informe de diseño (Evaluación 2, sección 6) con lo obtenido.
Fecha de ejecución automática: 09-12-2026. Versión: rama con carga CSV.

**Ambiente de la ejecución automática:** Python 3.13, Django 5.2.20, base SQLite en
memoria y MongoDB simulado (`InformeCargaEnMemoria`). No reemplaza la ejecución en el
ambiente de QA con Oracle y MongoDB reales: esas columnas quedan **pendientes** hasta
que el grupo las ejecute y adjunte evidencia (captura con fecha y usuario).

Comando: `python manage.py test tests --settings=tests.settings -v 2` → 77 pruebas, 0 fallas.

## Casos del plan

| Caso | Resultado esperado (diseño) | Resultado automático | Prueba | En QA (Oracle + MongoDB) |
| --- | --- | --- | --- | --- |
| PF-01 Carga válida, actualización y reintento | 2 leídas, 1 creada, 1 actualizada, 0 rechazadas, 0 fallidas; origen «Corredor – archivo»; un log por fila; reintento sin duplicados | Coincide: (2, 1, 1, 0, 0); 2 entradas de log con referencia a la carga; reintento deja 1 registro por llave | `test_cargas.PF01CargaValidaTests.test_flujo_completo` | Pendiente |
| PF-02 CSV inválido y suma | Fila 2 rechazada por suma 1.00000001; fila 3 por factor vacío; solo se crea la fila 4; resumen 3/1/0/2/0; encabezado ausente rechazado; formulario bloquea la suma | Coincide en los cinco puntos | `test_cargas.PF02CsvInvalidoTests.*`, `test_vistas.FlujoTests.test_suma_excedida_bloquea_y_conserva_datos` | Pendiente |
| PS-01 Aislamiento entre corredores (A01) | A opera lo suyo; lectura/escritura de B denegada; grilla y log de A sin datos de B; B intacto | Coincide. La denegación responde 404 (no revela que el registro existe) y queda en el log `nuam.seguridad` | `test_servicios.AislamientoTests.*`, `test_cargas.CargaSeguridadTests.test_otro_corredor_no_ve_ni_confirma_la_carga` | Pendiente |
| PS-02 Inyección (A03) | «ABC» en factor rechazado con campo y motivo; «Pago O'Connor <QA>» se guarda literal y se muestra como texto | Coincide por formulario y por CSV. Se muestra `Pago O&#x27;Connor &lt;QA&gt;` | `test_vistas.InyeccionTests.*`, `test_cargas.PF02CsvInvalidoTests.test_texto_en_factor_se_rechaza_ps02` | Pendiente |

## Controles adicionales verificados

| Control | Esperado | Resultado | Prueba |
| --- | --- | --- | --- |
| RN08 / HU11 esc. 4 | Si el log falla, el cambio no se confirma | Coincide | `test_servicios.IngresoTests.test_si_falla_el_log_no_se_confirma_el_cambio` |
| HU11 esc. 3 | El log no se edita ni se elimina | Coincide | `test_servicios.LogInmutableTests` |
| Control optimista (sección 4.3) | El segundo guardado concurrente se rechaza | Coincide | `test_servicios.ConcurrenciaTests` |
| RN03/RN04, HU06 esc. 3 | Modificar Bolsa crea local; anular la local devuelve vigencia a Bolsa | Coincide | `test_servicios.PrevalenciaTests` |
| Sección 5.3 | Bloqueo tras intentos fallidos | Coincide (5 intentos, 15 minutos, configurable) | `test_bloqueo` |
| MongoDB caído | No queda cabecera de carga huérfana en Oracle | Coincide | `test_cargas.CargaSeguridadTests.test_mongo_caido_no_deja_cabecera` |

## Diferencias y pendientes (ser honestos en la presentación)

- **RN01 sin validar con el ejemplo oficial.** La fórmula implementada
  (monto ÷ suma de montos 8 a 19) es un supuesto; falta el caso con base 368.745.318
  del Informe de Diagnóstico. Hasta agregarlo, HU03 esc. 2 no está aprobado.
- **Ejecución en QA real pendiente** (columna derecha). Repetir PF-01 y PF-02 con
  `docker compose --profile oracle-local up`, `migrate`, `datos_demo --confirmar` y
  la plantilla de `/cargas/plantilla.csv`; adjuntar capturas.
- HU08 (carga de montos DJ1948) no está implementada: solo carga de factores.
- Pruebas de estrés: no ejecutadas (fuera de alcance, D10 en Won't).

## Métricas

- Casos del plan con prueba automatizada: 4 de 4.
- Casos ejecutados en QA real: 0 de 4 (pendiente).
- Defectos abiertos conocidos: 1 (RN01 sin validar).
