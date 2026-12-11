# Lluvia observada del IDEAM

La plataforma usa registros reales de precipitación de siete estaciones automáticas del IDEAM alrededor de Pamplona.

## Fuente

- **Conjunto:** «Precipitación», registros de 10 min (5 min en Labateca y Cucutilla) de estaciones automáticas.
- **Portal:** datos.gov.co, identificador `s54a-sgyg` (<https://www.datos.gov.co/d/s54a-sgyg>).
- **Licencia:** CC BY-SA 4.0. Atribución: IDEAM. Consultado en diciembre de 2026.
- **Descarga:** `python scripts/descargar_ideam.py`. Baja los registros con lluvia (> 0) de cada estación a `data/ideam/<codigo>-lluvia.csv`. Baja también el número de registros por año a `data/ideam/cobertura.json`. Los registros en cero no se descargan, porque no aportan lámina y el portal no resiste esas consultas.
- **Procesamiento:** `python scripts/procesar_ideam.py` genera `data/ideam/resumen.json`. El backend lo sirve en `GET /api/ideam` y `GET /api/ideam/evento?fecha=AAAA-MM-DD`.

## Estaciones

| Estación | Código | Municipio | Paso (min) | Años completos | Media anual (mm) | Máx. diario (mm) |
|---|---|---|---|---|---|---|
| Universidad de Pamplona | 0016015120 | Pamplona | 10 | 2016-2020 | 847 | 69,7 (2018-10-10) |
| Mutiscua | 1602500063 | Mutiscua | 10 | 2019 | 776 | 30,4 (2019-09-18) |
| Puente López | 0037017040 | Chitagá | 10 | 2019, 2020 | 882 | 56,0 (2020-06-26) |
| Labateca | 0037015501 | Labateca | 5 | ninguno | — | — |
| Chinácota | 3701500114 | Toledo | 10 | 2020 | 1083 | 42,8 (2020-11-06) |
| Puente Capira | 0016027300 | Cucutilla | 10 | 2011-2012, 2014-2019 | 1511 | 88,0 (2012-10-15) |
| Cucutilla | 0016025501 | Cucutilla | 5 | 2019 | 745 | 37,1 (2019-05-31) |

Coordenadas y nombres tomados del mismo conjunto. Las estaciones se agregaron al catálogo del mapa (`data/pamplona-estaciones.geojson`).

## Control de calidad

1. **Duplicados.** Se conserva un registro por fecha. El portal publica algunas estaciones con dos nombres («… - AUT» y el nombre nuevo).
2. **Picos.** Se descartan registros de más de 50 mm en 10 min (300 mm/h).
3. **Ráfagas aisladas.** Se descartan las de 15 mm o más en 20 min o menos, sin lluvia 30 min antes ni después. Hay cinco casos, todos con firma de error:
   - Puente Capira repite tres veces la pareja 24,0 y 3,2 mm (2013-01-21, 2014-01-22 y 2014-02-27).
   - Universidad de Pamplona marca 25,6 y 28,1 mm el 2016-07-14 a las 14:50, en julio seco. Puente Capira registró 0,6 mm ese día.
   - Chinácota registra 17,0 mm el 2025-05-30.
4. **Sensor atascado.** Se descartan:
   - los días con lluvia en 2/3 o más de sus intervalos;
   - las rachas de 5 o más días seguidos con lluvia en 1/3 o más de los intervalos y 50 mm o más por día.

   En la Universidad de Pamplona esto marca la racha del **3 de diciembre de 2012 al 14 de enero de 2013**: 43 días seguidos de 50 a 274 mm, unos 6170 mm en plena temporada seca. Es unas siete veces la lluvia media anual de la estación.
5. **Año completo.** Un año se considera completo si cumple tres condiciones:
   - tiene al menos el 80 % de los registros esperados (52 560 a 10 min; 105 120 a 5 min);
   - perdió como máximo 7 días por el control 4;
   - su total no es menor que el 40 % de la mediana de los demás años completos. Por esta regla sale Puente Capira 2020, con 28 mm: el sensor registraba solo ceros.

   Los totales, la climatología y los máximos anuales usan solo años completos. El año 2026 se excluye por estar en curso.

La cobertura se cuenta con los registros que publica el portal. Un cero dentro de un año completo puede ser lluvia nula o un vacío de registro: la plataforma lo rotula así.

## IDF indicativa (Universidad de Pamplona)

Pasos:

1. Máximos anuales de la lluvia acumulada en ventanas móviles de 10 a 1440 min (2016-2020).
2. Ajuste de Gumbel por momentos: x_T = μ + K_T·σ, con K_T = −(√6/π)(0,5772 + ln ln(T/(T−1))) (Chow, Maidment y Mays, 1988, §12.2).
3. Ajuste de i = K·T^m/(t + c)^n por mínimos cuadrados en logaritmos, con c buscado en una malla de 0,5 min.

Resultado:

- **i = 1269,87 · T^0,1523 / (t + 26,0)^0,8809** [mm/h; t en min], con R² = 0,980.
- Con solo 5 años completos la curva es **indicativa**. No es la IDF oficial del IDEAM y no sirve para diseño según la Resolución 0330 de 2017. En la plataforma se carga con el botón «Usar IDF ajustada…» del bloque IDF.

| t (min) | T = 2 | 5 | 10 | 25 | 50 | 100 |
|---|---|---|---|---|---|---|
| 10 | 63,3 | 77,3 | 86,6 | 98,3 | 107,0 | 115,6 |
| 30 | 36,5 | 45,6 | 51,7 | 59,3 | 65,0 | 70,6 |
| 60 | 25,8 | 33,2 | 38,0 | 44,2 | 48,7 | 53,2 |
| 120 | 16,1 | 20,6 | 23,6 | 27,3 | 30,1 | 32,9 |
| 360 | 7,3 | 8,9 | 10,0 | 11,3 | 12,3 | 13,3 |
| 1440 | 2,2 | 2,6 | 2,9 | 3,3 | 3,5 | 3,8 |

Intensidades de Gumbel en mm/h.

## Eventos

`eventos_universidad` lista los 20 días de mayor lluvia en la Universidad de Pamplona (años completos). Cada día incluye:

- la lámina diaria de las demás estaciones cuyo año también es completo;
- el hietograma de 10 min de la estación principal.

Sin fecha, `/api/ideam/evento` devuelve el día con más estaciones válidas: el **18 de septiembre de 2019**, con 5 estaciones y entre 30,2 y 38,9 mm. En *Precipitación* se carga automáticamente y alimenta Thiessen, isoyetas e IDW.

## Contexto de la zona (fuentes web)

- La lluvia media anual en la cuenca del Pamplonita varía entre unos 900 mm en el valle y unos 2700 mm en el norte, según Minambiente, Plataforma colaborativa 4. Las estaciones procesadas están dentro de ese rango.
- Según Vanguardia (10 de julio de 2026), las lluvias de julio de 2026 causaron emergencias en Cácota, Chitagá, Pamplona, Labateca y Toledo.
- La Universidad de Pamplona construyó curvas IDF para el sector Los Alpes con los métodos de Díaz-Granados y Silva (repositorio CORE, core.ac.uk/download/230759615.pdf).
