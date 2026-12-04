# Auditoría científica — diciembre de 2026

Alcance: `backend/science.py`, `backend/scenario.py`, `backend/terrain.py`, `backend/learning.py`, `backend/app.py` y el despliegue en Render, sobre `main` en el commit `ddef556`. Método: lectura línea a línea, comparación con la fuente primaria de cada ecuación, pruebas independientes (`tests/test_verificacion_independiente.py`) y cálculos reproducibles sobre las capas de `data/`.

Severidad: **alta** (resultado incorrecto o inutilizable en un caso de uso previsto), **media** (sesgo cuantificable o hipótesis fuera de rango), **baja** (claridad o robustez), **conforme** (verificado sin observaciones).

## Resumen

| ID | Severidad | Tema | Estado |
| --- | --- | --- | --- |
| A-01 | Alta | D8 sobre DEM sin acondicionar trunca las cuencas | Abierto, prueba `xfail` estricta |
| A-02 | Alta | `libexpat1` ausente en la imagen Docker: 500 en `/api/terrain*` en producción | Corregido en la rama `claude/nice-davinci-887wsr` |
| A-03 | Media | CN compuesto por ponderación de CN subestima la escorrentía | Abierto |
| A-04 | Media | Pico SCS con la duración total de la tormenta como bloque efectivo | Abierto |
| A-05 | Media | Intensidad y Tc son entradas libres: sin IDF ni método de Tc | Abierto |
| A-06 | Media | Red de estaciones insuficiente para interpolar dentro del municipio | Limitación de datos |
| A-07 | Baja | El DEM es de superficie (DSM): pendientes y rutas urbanas miden techos y copas | Documentado parcialmente |
| A-08 | Baja | Volumen «racional» C·P·A no forma parte del método racional | Documentado |
| C-01…C-08 | Conforme | Racional, SCS-CN, SWAT, factor 0,208, Thiessen, IDW, áreas, ML sintético | Verificado |

## Hallazgos

### A-01 (alta). D8 opera sobre el DEM sin acondicionar

> **Estado: corregido** en la rama `claude/nice-davinci-887wsr` (quema de cauces IGAC y relleno *priority-flood* + ε). Resultados y sensibilidad en [13](13-acondicionamiento-y-terreno-urbano.md). Quedan pendientes la resolución de mesetas sin ε (Barnes et al., 2014b) y el ajuste de la salida al cauce.

`terrain._d8` asigna dirección solo si existe un vecino estrictamente más bajo y conserva las depresiones como salidas («sumideros sin salida»). Copernicus GLO-30 es un modelo de superficie con artefactos de vegetación, edificios, terraplenes y puentes, así que las depresiones espurias interrumpen la red de drenaje.

Medición sobre `data/pamplona-dem.tif` reproyectado a EPSG:9377 (1261 × 975 celdas de 30,66 m):

- 1739 celdas sin dirección. De ellas, 1578 son depresiones interiores, no contiguas al borde ni a NoData.
- Área contribuyente máxima en todo el dominio (≈ 1150 km²): **15,7 km²** sin acondicionar.
- Tras un relleno *priority-flood* con incremento ε = 10⁻⁴ m (Barnes, Lehman y Mulla, 2014): **351,1 km²**, sin depresiones interiores. Se modifican 4303 celdas (0,35 %), con un relleno máximo de 27,2 m.

Consecuencia: una salida sobre el río Pamplonita aguas abajo de la cabecera devuelve una fracción de su cuenca real. Las áreas, las rutas de flujo y los escenarios espaciales derivados heredan el error. La advertencia actual de la interfaz no basta, porque el usuario no puede saber cuánto falta.

Recomendación:

1. Acondicionar el DEM antes de D8: *priority-flood* con ε, o *breaching* (excavación de mínimo costo), que altera menos el relieve en cauces cortados por puentes (Lindsay, 2016).
2. Resolver las zonas planas con el gradiente hacia el borde más bajo y desde el más alto (Barnes, Lehman y Mulla, 2014b).
3. Opcional: «quemar» la red de drenaje IGAC 1:25 000 incluida en `data/` para forzar los cauces conocidos, y documentar la profundidad usada.
4. Informar al usuario el número de celdas modificadas y el relleno máximo.
5. Al implementarlo, la prueba `test_depresion_espuria_no_debe_truncar_la_cuenca` pasará a XPASS. Por ser estricta, fallará hasta que se retire su marca `xfail`.

El algoritmo está en [04 §4.1](04-algoritmos-y-pseudocodigo.md). La estimación inicial de decenas de segundos en Python puro resultó pesimista: con listas de Python, `heapq` y la cola FIFO de depresiones tarda ≈ 2–4 s sobre 1,2 millones de celdas. Conviene precalcular el DEM acondicionado del dominio por defecto al arrancar o en `data/`, o usar una biblioteca compilada como RichDEM, WhiteboxTools o pysheds, verificando su licencia.

### A-02 (alta). Dependencia nativa ausente en el contenedor

En producción, `/api/terrain`, `/api/terrain/{capa}` y `POST /api/terrain/catchment` respondían HTTP 500. La causa es `ImportError: libexpat.so.1`: `python:3.12-slim` se basa ahora en Debian 13 y no incluye `libexpat1`, que las ruedas de `rasterio` 1.4 enlazan. Se reprodujo en Docker y se comprobó la corrección. El CI no lo detectaba porque solo consultaba `/api/health`. La rama añade `libexpat1` al `Dockerfile` y una consulta a `/api/terrain` en el CI.

### A-03 (media). CN compuesto por ponderación de números de curva

`app.surface_parameters` pondera por área los CN de las fracciones impermeable, vegetal y restante, y aplica SCS-CN una sola vez. Como Pe(CN) no es lineal, Pe(Σ wᵢCNᵢ) ≠ Σ wᵢPe(CNᵢ). Caso verificable: 20 % impermeable con CN 98 y 80 % permeable con CN 70, con P = 50 mm.

- CN ponderado de 75,6: Pe = 9,77 mm.
- Cálculo por subáreas: 0,2·44,28 + 0,8·5,81 = 13,50 mm.

La ponderación de CN subestima un 28 % y oculta el aporte de las superficies impermeables en lluvias moderadas. TR-55 ofrece procedimientos específicos para áreas impermeables conectadas y no conectadas. Recomendación: calcular Pe por fracción y ponderar las láminas (y por celda en el modelo distribuido). Para el coeficiente C del método racional la ponderación por área es lineal y correcta. Prueba: `test_cn_compuesto_subestima_la_escorrentia_de_subareas`.

### A-04 (media). Pico del hidrograma unitario SCS

`runoff` calcula $T_p = D/2 + 0{,}6\,T_c$ y $Q_p = 0{,}208\,A\,P_e/T_p$, con D igual a la duración total de la tormenta. La ecuación corresponde al hidrograma unitario de duración D aplicado a un bloque de exceso uniforme. Con SCS-CN el exceso no es uniforme en el tiempo, porque empieza cuando se agota Ia. NEH 630, capítulo 16, recomienda incrementos de duración del orden de 0,133 Tc **[verificar cifra exacta en la edición vigente]** y la convolución de los incrementos de exceso. El código lo advierte, pero el resultado se muestra como «caudal pico». Recomendación: implementar hietograma → exceso incremental → convolución con el hidrograma unitario adimensional ([04 §4.6](04-algoritmos-y-pseudocodigo.md)), y conservar la fórmula de un bloque solo como verificación.

### A-05 (media). Intensidad y tiempo de concentración son entradas libres

El método racional exige la intensidad de diseño para una duración igual a Tc y un período de retorno dados. La plataforma recibe i y Tc del usuario sin una curva IDF ni un método de Tc, y señala cuando D < Tc. Recomendación: módulo de Tc con varias fórmulas y sus rangos de validez ([02 §10](02-ecuaciones-y-unidades.md)), y módulo IDF con origen explícito: IDEAM, ajuste local de series de DHIME o, con advertencia, curvas sintéticas regionales.

### A-06 (media). Densidad de estaciones

El catálogo IDEAM incluido tiene tres estaciones en el municipio: PAMPLONA 16010300 (pluviométrica, suspendida), ISER PAMPLONA 16015020 (climatológica principal, activa) y UNIVERSIDAD DE PAMPLONA - AUT 16015120 (agrometeorológica, en mantenimiento). Las tres están a menos de 4,5 km entre sí, cerca de la cabecera, en un municipio de ≈ 298 km² con 2300 m de desnivel. Thiessen, isoyetas e IDW no pueden representar el gradiente orográfico con esa red. Un kriging no tiene variograma estimable. Recomendación: incorporar estaciones vecinas (Cácota, Chitagá, Mutiscua, Pamplonita y otras **[verificar códigos en el catálogo]**), productos satelitales (CHIRPS, IMERG) como covariable y la elevación como deriva externa ([02 §5](02-ecuaciones-y-unidades.md)).

### A-07 (baja). Modelo de superficie en la ciudad

La pendiente media de 14,1° en la cabecera y las rutas D8 urbanas se calculan sobre techos, árboles y calles mezclados en celdas de 30 m. Recomendación: rotular las capas como «superficie (DSM)» y evaluar FABDEM (Hawker et al., 2022, con bosques y edificios removidos; licencia no comercial **[verificar]**) o un DTM local para la escala urbana.

### A-08 (baja). Volumen del método racional

El método racional estima un caudal pico. El volumen C·P·A es una aproximación de evento que añade la plataforma, y ya figura así en `docs/metodologia.md`. Se recomienda no rotularlo «Racional» en los indicadores principales para no sugerir que pertenece al método.

## Elementos conformes

- **C-01.** El método racional $Q = C\,i\,A/3{,}6$ es dimensionalmente correcto, con el límite de 80 ha según HEC-22 y la Resolución 0330 de 2017, artículo 135.
- **C-02.** SCS-CN coincide con TR-55: $S = 25400/CN - 254$, $I_a = 0{,}2S$, Pe nulo si P ≤ Ia, balance P = Ia + Fa + Pe y consistencia en pulgadas (2,893 in = 73,48 mm).
- **C-03.** Las correcciones de humedad antecedente siguen SWAT (Neitsch et al., 2011, ec. 2:1.1.4–2:1.1.5). CN₃ ≤ 100 en todo el dominio.
- **C-04.** El factor 0,208 equivale a 484 en unidades inglesas: 484·0,3048³/(2,58999·25,4) = 0,2083.
- **C-05.** Thiessen por intersección de semiplanos verifica que los pesos sumen 1, dependan solo de la geometría y admitan estaciones exteriores.
- **C-06.** IDW de Shepard (1968) es exacto en las estaciones y queda acotado por el rango observado. Las isoyetas por triángulos lineales conservan el área.
- **C-07.** Las áreas usan una proyección azimutal equivalente local para polígonos y EPSG:9377 para el DEM. La pendiente usa diferencias centrales con la transformada inversa correcta: atan(0,1) = 5,7106° en un plano sintético.
- **C-08.** El aprendizaje automático declara datos sintéticos (`field_validated: false`) y advierte que pendiente y elevación no influyen en el objetivo.
