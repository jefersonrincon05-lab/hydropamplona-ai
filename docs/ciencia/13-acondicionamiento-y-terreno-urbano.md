# 13. Acondicionamiento del DEM y terreno urbano (diciembre de 2026)

Este documento registra la corrección del hallazgo **A-01** ([auditoría](auditoria-2026-12.md)) y la incorporación del DTM de la cabecera derivado de la cartografía IGAC 1:1000 ([12](12-evaluacion-datos-locales.md)). Todas las cifras se calcularon el 4 de diciembre de 2026 con el código y los datos de esta rama, y se reproducen con los scripts citados.

## 13.1 Qué cambió en el código

`backend/terrain.py`:

1. **Quema de cauces** (`burn_streams`). Antes del relleno, las celdas que cruzan los cauces conocidos bajan una profundidad fija *h*. Las líneas marcan las celdas que atraviesan; los cauces de doble línea (polígonos), a menudo más estrechos que la celda, marcan todas las celdas que tocan. Es la forma más simple de *stream burning*, cuyas ventajas y artefactos discute Lindsay (2016).
2. **Relleno *priority-flood* + ε** (`priority_flood_epsilon`), algoritmo 3 de Barnes, Lehman y Mulla (2014), con cola FIFO para las celdas de depresión o meseta. Las semillas son las celdas del borde de la grilla y las vecinas (8) de NoData. ε es el siguiente número de coma flotante representable (`math.nextafter`). Así, cada celda que no es semilla tiene un vecino estrictamente más bajo, y las mesetas quedan orientadas hacia su punto de desborde.
3. La **elevación, la pendiente y las curvas** se calculan siempre con el DEM original. Solo la dirección D8, la acumulación, la delimitación y la exportación `conditioned` usan el DEM acondicionado.
4. Cada respuesta incluye un bloque `conditioning` con el método, las celdas quemadas, la profundidad, las celdas rellenadas, el relleno máximo, el volumen de relleno y las referencias.
5. El resultado del procesamiento se guarda en caché (dos entradas, una por DEM integrado). En esta máquina, el DSM del municipio (1,23 millones de celdas válidas) tarda ≈ 4,5 s la primera vez; el DTM de la cabecera, ≈ 1,1 s. El pico de memoria del proceso, tras analizar ambos terrenos, delimitar una cuenca y exportar la acumulación, es de 361 MB, frente a 313 MB del código anterior con un solo terreno. Cabe en los 512 MB del plan gratuito de Render, con poco margen.

`backend/app.py`:

- `GET /api/terrain`, `POST /api/terrain/catchment` y `GET /api/terrain/{capa}` aceptan `fuente=municipio|cabecera` (por defecto `municipio`) y `acondicionar=true|false` (por defecto `true`). Con `false` se reproduce el D8 anterior, para comparar.
- Los DEM cargados por el usuario se acondicionan con relleno, pero sin quema, porque no hay cauces asociados.
- Nueva capa exportable `conditioned`: la elevación acondicionada.

## 13.2 DEM del municipio (Copernicus GLO-30, DSM de 30 m) con drenaje IGAC 1:25 000

Script: [`scripts/sensibilidad_acondicionamiento.py`](scripts/sensibilidad_acondicionamiento.py). Métrica de concordancia: fracción de las celdas de la red D8 con área contribuyente ≥ 1 km² que quedan a ≤ 2 celdas (61 m) de un cauce IGAC. Con quema, esta métrica es en parte circular.

| Configuración | Área contribuyente máxima | Máxima dentro de la cabecera | Celdas de salida D8 | Concordancia con IGAC | Celdas rellenadas / relleno máx. |
| --- | --- | --- | --- | --- | --- |
| Sin acondicionar (código anterior) | 15,7 km² | 4,1 km² | 1739 | 95,5 % | — |
| Relleno, sin quema | 351,1 km² | 36,3 km² | 162 | 96,1 % | 4331 / 27,2 m |
| Quema 2 m + relleno | 351,1 km² | 36,3 km² | 168 | 96,7 % | 4505 / 27,9 m |
| **Quema 5 m + relleno (adoptado)** | 351,1 km² | 36,3 km² | 181 | 97,3 % | 5653 / 29,0 m |
| Quema 10 m + relleno | 350,8 km² | 36,3 km² | 203 | 97,9 % | 7671 / 34,0 m |
| Quema 20 m + relleno | 350,8 km² | 36,3 km² | 220 | 98,4 % | 9973 / 40,1 m |

Lectura:

- **El relleno es lo que corrige A-01.** El área contribuyente máxima pasa de 15,7 a 351,1 km². El área que drena por el punto más bajo de la cabecera pasa de 4,1 a 36,3 km². Esta última cifra es un resultado topográfico del DSM, no validado contra una delimitación oficial de la cuenca del Pamplonita en ese punto **[verificar con el POMCA]**.
- La quema casi no cambia las áreas a escala de cuenca. Sí acerca la red derivada a los cauces IGAC, de forma monótona con *h* y sin una meseta clara.
- Se adoptó *h* = 5 m como valor intermedio. Es un **parámetro de método, no un dato medido**. Afecta a 110 776 celdas (≈ 9 % del dominio), porque la red 1:25 000 es densa. El efecto de quemar en exceso, con cauces paralelos cuando el vector está desplazado respecto al DEM, crece con *h* (Lindsay, 2016).
- Las 181 celdas de salida que quedan están en el borde de la grilla o junto a NoData.

## 13.3 DTM de la cabecera (IGAC 1:1000)

### Generación
`data/preparar_terreno_urbano.py` construye un TIN lineal sobre uno de cada dos vértices de las 3013 curvas `CNivel`, con la cota del atributo `CNAltura` y no la Z del vértice. Lo evalúa en celdas de 2 m en EPSG:9377, recorta a la cobertura `MDANMu` y produce:

| Archivo | Celda | Celdas válidas | Tamaño | Uso |
| --- | --- | --- | --- | --- |
| `data/pamplona-dtm-cabecera-2m.tif` | 2 m | 1 625 506 | 2,8 MB | Producto de referencia (futuro nivel 3, hidráulica 2D) |
| `data/pamplona-dtm-cabecera-4m.tif` | 4 m (promedio) | 407 967 | 0,8 MB | Análisis web; el de 2 m supera el límite de 1,5 millones de celdas de la grilla |
| `data/pamplona-drenaje-cabecera.geojson` | — | 485 líneas `Drenaj_L` y 12 polígonos `Drenaj_R` | 0,15 MB | Quema de cauces |

La capa `Drenaj_L` resultó ser sobre todo cárcavas y drenajes menores de ladera. El río Pamplonita y las quebradas principales vienen como polígonos de doble línea en `Drenaj_R`: 12 polígonos con 0,034 km² de área. Por eso se queman ambas capas. La Z de `Drenaj_L` es 0 en el 99,99 % de los vértices, así que no sirve como línea de quiebre con cota.

### Sensibilidad de la quema
Mismo script. Celda de 4 m. *Precisión*: fracción de las celdas de la red D8 a ≤ 8 m del drenaje IGAC. *Cobertura*: fracción de las celdas del drenaje IGAC a ≤ 8 m de la red D8.

| Quema | Umbral 0,01 km² (precisión / cobertura) | 0,05 km² | 0,2 km² |
| --- | --- | --- | --- |
| Solo relleno | 32,9 % / 36,8 % | 48,1 % / 18,8 % | 60,2 % / 10,5 % |
| 1 m | 37,9 % / 43,4 % | 52,6 % / 22,5 % | 61,2 % / 11,3 % |
| **2 m (adoptado)** | 40,4 % / 47,0 % | 57,9 % / 24,0 % | 64,7 % / 12,3 % |

Sin acondicionar, el área contribuyente máxima del DTM urbano es de 0,15 km², con 5696 salidas. Con relleno y quema de 2 m es de 6,09 km², con 105 salidas, 7162 celdas rellenadas y un relleno máximo de 2,8 m. Se adoptó 2 m porque supera el intervalo de las curvas (1 m), que es la altura de los escalones del TIN, y así el cauce cartografiado domina sobre las terrazas.

### Lectura y limitaciones
- **La concordancia baja no es, por sí sola, un error del DTM.** En el centro urbano la red D8 traza rutas por calles y por quebradas posiblemente canalizadas o cubiertas que el IGAC no dibuja como drenaje. Los drenajes menores de ladera de `Drenaj_L` tienen áreas menores que los umbrales.
- El relleno con ε produce **tramos rectos artificiales** en las mesetas del TIN, por ejemplo en las terrazas planas del sur. Barnes, Lehman y Mulla (2014b) lo resuelven con gradientes hacia el borde bajo y desde el alto; queda pendiente.
- **El DTM cubre solo la cabecera.** Las quebradas que nacen fuera, y el propio Pamplonita aguas arriba, entran por el borde sin su área aportante. Para áreas de cuenca se usa el DEM del municipio; el DTM urbano sirve para las rutas de flujo locales y, en el futuro, para la hidráulica 2D con hidrogramas de entrada en el borde.
- **El datum vertical sigue sin resolver** (diferencia mediana de +3,47 m con Copernicus, [12](12-evaluacion-datos-locales.md)). Los dos terrenos se procesan por separado y nunca se mezclan.
- El TIN de curvas no representa bordillos, cunetas, sumideros ni coberturas de quebradas. Los puentes no se modelan como aberturas.

## 13.4 Pruebas independientes añadidas

En `tests/test_verificacion_independiente.py` (detalle en [08](08-casos-de-prueba.md)):

- `test_relleno_cuenco_calculado_a_mano`: cuenco de 5×5 con desborde a 7 m. Las 9 celdas interiores quedan en 7 m + ε, y el volumen de relleno es de 21 m·celda.
- `test_relleno_coincide_con_referencia_independiente` (4 semillas aleatorias, con NoData): el relleno coincide, a menos de 10⁻⁹ m, con una implementación separada del algoritmo iterativo de Planchon y Darboux (2001) sin ε. Además se comprueba el invariante de que toda celda interior tiene un vecino estrictamente más bajo.
- `test_meseta_drena_hacia_su_unica_salida`: una meseta con una sola salida queda sin dirección si no se acondiciona; acondicionada, drenan las 49 celdas.
- `test_acumulacion_conserva_celdas_y_no_deja_sumideros_interiores`: tras el relleno no quedan salidas interiores.
- `test_quema_de_cauce_desvia_la_red_hacia_la_linea`: plano inclinado con una línea en diagonal quemada 5 m.
- `test_depresion_espuria_no_debe_truncar_la_cuenca` deja de ser `xfail`: ahora pasa.
- `tests/test_api.py::test_bundled_terrains_are_conditioned_and_documented`: los dos terrenos integrados vía API.

## 13.5 Licencia de los productos derivados

El DTM y el drenaje de la cabecera derivan de la cartografía básica IGAC 1:1000 descargada de Colombia en Mapas. El IGAC adoptó en 2020 la licencia CC BY 4.0 para sus datos abiertos, y su procedimiento PC-GET-03 la cita. Sin embargo, no se encontró una ficha que lo confirme para este conjunto concreto: **[verificar la licencia en los metadatos del producto en Colombia en Mapas]**. Mientras tanto se publican solo productos derivados y recortados, con atribución en las etiquetas del GeoTIFF y en `docs/fuentes.md`. No se publicaron capas del PBOT 2015 ni datos prediales.

## 13.6 Visualización 3D

La vista «Ver 3D» del mapa se rehízo con WebGL (three.js, cargado solo al abrirla, ≈ 134 KB comprimidos):

- **Malla.** `analyze_dem` devuelve `scene`: el DEM promediado por bloques hasta 320 vértices por lado. Para la cabecera son 232 × 279 vértices cada 16 m; para el municipio, 316 × 244 cada 123 m. La vista anterior usaba 48 × 48 puntos, con unos 80 m entre puntos en la cabecera. La respuesta se comprime con gzip.
- **Red D8 a resolución completa.** `scene.network` contiene los tramos celda → destino con área contribuyente ≥ 0,01 km², hasta 15 000 tramos; en el municipio el umbral sube a ≈ 2 km² por ese límite. Se dibujan sobre la malla y se rotulan como área topográfica, no inundación.
- **Capas sobre el terreno.** Cauces IGAC (en el municipio, ocultos al inicio porque la red 1:25 000 es muy densa), cuenca delimitada con su punto de salida, y huellas de edificaciones IGAC 1:1000 en la cabecera (`data/pamplona-edificaciones-cabecera.geojson`, 4281 polígonos, sin identificadores).
- **Ubicación de las capas.** Las capas en lon/lat se sitúan con un ajuste afín a x/y del CRS de la malla. El error máximo en los vértices muestreados es de 0,09 m en la cabecera y 6,4 m en el municipio, menor que la separación de la malla en ambos casos.
- **Edificios sin altura.** La capa `Constr_R` no informa alturas ni pisos. No se estiman con DSM − DTM mientras no se resuelva el desfase de datum de ≈ 3,5 m, así que solo se dibujan las huellas.
- Escala vertical de 1× a 5×, giro, zoom y desplazamiento con el ratón.
- Pruebas: `test_promedio_de_bloques_calculado_a_mano`, `test_malla_3d_conserva_georreferencia_y_elevaciones` y `test_red_d8_de_la_malla_une_celdas_vecinas_sobre_el_umbral`.

El pico de memoria del servidor con ambos terrenos se mantiene en ≈ 360 MB.

## 13.7 Siguientes pasos
1. Resolver las mesetas con Barnes, Lehman y Mulla (2014b) en lugar de ε.
2. Desplazar automáticamente el punto de salida a la celda de mayor acumulación en un radio dado, con la distancia reportada.
3. Confirmar el datum vertical con el IGAC y unir ambos terrenos con una transición documentada.
4. Comparar la cuenca del Pamplonita en un punto de control con la delimitación del POMCA de CORPONOR.
5. Modelar puentes y coberturas como aberturas, y añadir líneas de quiebre (bordillos, vías) para el nivel 3.
6. Hidráulica 2D sobre el DTM de 2 m: profundidad y velocidad del agua, que se podrían mostrar en esta misma vista 3D, rotuladas como no calibradas.
