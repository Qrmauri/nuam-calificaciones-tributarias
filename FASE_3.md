# Fase 3: cálculo de factores y validaciones

Registro histórico. Consultar [README.md](README.md) e [INTEGRACION.md](INTEGRACION.md)
para la versión unificada 0.6.0 y [resultados actuales](docs/RESULTADOS_PRUEBAS.md).
Las reglas tributarias siguen pendientes de validación por nuam.

Actualización del 7 de diciembre de 2026: ya se integró Oracle local y se ejecutaron
las pruebas de cuentas y sesiones; ver [ORACLE_LOCAL.md](ORACLE_LOCAL.md). La validación
de las reglas tributarias y la homologación por nuam continúan pendientes.

Alcance acordado el 7 de diciembre de 2026: servicio de cálculo con Decimal,
validaciones y demostración por consola. Oracle sigue siendo la base definitiva.
Esta fase no consulta ni modifica datos persistidos y no requiere SQLite.

## Reglas acordadas para esta implementación

- Base de cálculo: suma de los montos asociados a F8–F19.
- Para cada factor expresamente declarado calculable por monto/base: monto / base.
- Resultado de cálculo: ocho decimales, con ROUND_HALF_UP.
- Ingreso directo: de 0 a 1 inclusive, con máximo ocho decimales. No se redondean
  entradas directas con precisión excesiva para convertirlas en válidas.
- Suma de los factores finales F8–F19: máximo 1, sin tolerancia.
- Base cero, montos negativos, entradas float/booleanas, valores no finitos y datos
  faltantes se rechazan con un error identificable.

El usuario autorizó **como propuesta provisional** el redondeo y el límite estricto.
La política D03 aún debe validarse con nuam. Por ejemplo, seis montos iguales pueden
producir seis factores de 0,16666667: la suma 1,00000002 se rechaza. No se reduce
automáticamente el último factor para ajustar la suma.

## Fórmulas y obligatoriedad explícitas

No se dispone del HDU ni de la homologación completa. El servicio no asigna fórmulas
automáticas a todos los factores F8–F37 ni inventa sus nombres tributarios.

`calcular(montos, calculables=..., obligatorios=...)` exige declarar ambos conjuntos.
El conjunto calculable debe incluir F8–F19, porque son necesarios para comprobar la
base y RN02. Todo factor calculable debe tener un monto explícito; un vacío no es cero.
Los factores obligatorios deben estar cubiertos por las reglas declaradas.
Un monto que no tenga regla declarada se rechaza en vez de ignorarse.

`validar(factores, obligatorios=...)` permite revisar factores ingresados directamente.
Siempre necesita los doce valores de F8–F19 para evaluar su suma. Los otros factores
solo son obligatorios cuando se declaran así. Un valor opcional vacío se conserva
como `None`, mientras que un cero explícito se conserva como cero. Los factores
omitidos y opcionales no se generan ni se completan implícitamente.

La selección de factores calculables y obligatorios debe proceder de una configuración
del servidor validada con el negocio; no se debe aceptar de parámetros enviados por
usuarios de las futuras pantallas o archivos.

## Contrato del servicio

- Las claves son enteros entre 8 y 37.
- Los valores pueden ser Decimal, enteros exactos o texto decimal con punto, sin
  separadores de miles ni notación científica textual. La conversión de formatos
  locales y CSV corresponde a sus futuras capas de entrada.
- Las entradas tienen un límite técnico de 256 caracteres/dígitos y exponente
  decimal de magnitud máxima 256. No representa un largo tributario aprobado ni
  implica que todos esos valores quepan en el futuro esquema Oracle.
- El cálculo utiliza un contexto decimal local de precisión 1024, aislado del contexto
  del llamador, para no perder cifras relevantes antes de redondear a ocho decimales.
- La salida contiene base, factores y suma, mediante un resultado inmutable.
- Los errores `ErrorFactores` exponen `codigo` y `factor`, útiles para indicar el campo
  en una futura interfaz o fila CSV. El servicio no guarda ni altera calificaciones.

## Ejemplo ficticio para estudiar

Si M8 = 60, M19 = 40, M25 = 20 y los restantes montos de la base son cero explícito:

| Resultado | Valor |
| --- | --- |
| Base M8–M19 | 100 |
| F8 | 0,60000000 |
| F19 | 0,40000000 |
| F25, declarado calculable por monto/base | 0,20000000 |
| Suma F8–F19 | 1,00000000 |

M25 no aumenta la base y F25 no integra la suma restringida de F8–F19.
El ejemplo demuestra el algoritmo, no una homologación oficial de certificados.

```powershell
docker compose up -d --build --wait
docker compose exec web python manage.py demostrar_calculo
docker compose exec web python manage.py test tests.test_calculo --settings=tests.settings -v 2
docker compose exec web python manage.py test tests --settings=tests.settings -v 1
```

Alternativa nativa, desde la carpeta del proyecto con un entorno virtual instalado:

```powershell
.\.venv\Scripts\python.exe manage.py demostrar_calculo --settings=tests.settings
.\.venv\Scripts\python.exe manage.py test tests --settings=tests.settings
```

La demostración serializa los decimales como texto, evitando convertirlos a float.
No necesita una cuenta de negocio porque es un comando técnico local con datos ficticios,
no un endpoint web ni una operación de ingreso sobre Oracle.

## Archivos creados y modificados

- `calculo/validation.py`: errores, tipos de entrada y validación numérica.
- `calculo/services.py`: cálculo y validación RN02, con salida inmutable.
- `calculo/management/commands/demostrar_calculo.py` e inicializadores del paquete.
- `tests/test_calculo.py`: 27 casos nuevos, sin acceso a bases de datos.
- `compose.yaml`, `config/views.py`, `tests/test_health.py`, `README.md`,
  `COLABORACION.md` y este registro: versión y documentación de la entrega.

Los 27 casos nuevos más los 43 anteriores forman una suite de 70 pruebas.
Las 70 pruebas se ejecutaron y aprobaron en Windows y en el contenedor Linux
`nuam-web:0.3.0`. La configuración Compose se validó y la demostración por consola
funcionó en ambos entornos. No se accedió a Oracle ni se aplicaron migraciones.
El ejemplo numérico del informe se comprueba en su modalidad de factores directos.
No se declara reproducido el cálculo original de base 368.745.318: faltan los montos
originales del diagnóstico y el código citado por el informe.

## Glosario para exponer

| Concepto | Explicación en el proyecto |
| --- | --- |
| Decimal | Tipo que permite trabajar con números decimales sin convertirlos a float. |
| Base de cálculo | Suma de los montos de F8 a F19 usada como denominador. |
| Factor | Cociente o valor directo asociado a un número F8–F37. |
| Cuantización | Fijar la precisión de salida en ocho posiciones decimales. |
| ROUND_HALF_UP | Redondeo al más cercano; los empates se alejan de cero. |
| Validación de rango | Comprobar que el factor esté entre 0 y 1. |
| Límite estricto | Rechazar toda suma mayor que 1, sin margen automático. |
| Campo opcional | Puede faltar si las reglas lo permiten; no equivale a cero. |
| Servicio reutilizable | Un mismo cálculo para futuras pantallas y cargas CSV. |
| Inmutabilidad | El resultado no puede editarse accidentalmente después de validarlo. |

Para la exposición: «Centralizamos el cálculo en un servicio independiente de las
pantallas y la base de datos. Usamos Decimal, comprobamos los datos antes de calcular
y validamos la suma sobre los factores finales. La homologación y el redondeo todavía
deben aprobarse con nuam antes de aceptar las reglas tributarias definitivas».

## Pendientes

- Obtener y validar el HDU, la homologación, las fórmulas exactas y la obligatoriedad.
- Confirmar D03 y resolver qué hacer cuando el redondeo produce una suma excedida.
- Configurar Oracle y ejecutar la integración pendiente de fase 2.
- Integrar este servicio a las pantallas y cargas cuando se autoricen esas fases.
  Toda futura escritura y su LogOperacion deben compartir transacción Oracle.

Los permisos de ADMIN permanecen como estaban, a la espera del acuerdo del grupo.

Referencia técnica: [decimal de Python 3.14](https://docs.python.org/3.14/library/decimal.html).
