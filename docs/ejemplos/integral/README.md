# Ejemplo integral: la lluvia real del 18 de septiembre de 2019 en Pamplona

Este ejemplo recorre la plataforma de principio a fin con datos reales:

- registros de 10 minutos del IDEAM;
- la cuenca del río Pamplonita delimitada sobre el DEM;
- el cálculo de escorrentía;
- una tormenta de diseño con la IDF ajustada a la estación de la ciudad;
- la simulación 3D de toda la zona;
- los entregables (PDF, Excel y ZIP).

Las capturas y los archivos de esta carpeta salen de la plataforma, generados con un navegador automático sobre la versión de esta rama. Se pueden repetir clic a clic.

> **Alcance.** Es una estimación hidrológica de evento. No es un modelo hidráulico de inundación ni un pronóstico. Las animaciones de lluvia del visor 3D son ilustrativas; el agua que se acumula proviene del modelo de escorrentía sobre D8.

## 1. Contexto: qué estaciones hay y qué tan confiables son

**Contexto de Pamplona → «Lluvia observada · estaciones automáticas IDEAM»**

La plataforma descargó la precipitación de siete estaciones automáticas (datos.gov.co, conjunto `s54a-sgyg`, CC BY-SA 4.0) y les aplicó un control de calidad. El procedimiento está en [docs/datos-ideam.md](../../datos-ideam.md).

- La estación **Universidad de Pamplona [0016015120]** tiene 5 años completos (2016-2020) y promedia **847 mm/año**.
- Su régimen es bimodal, con el máximo en noviembre (150 mm).
- Se descartaron 43 días de **sensor atascado**, del 3 de diciembre de 2012 al 14 de enero de 2013. Esos días suman unos 6170 mm en temporada seca.
- También se descartaron dos ráfagas aisladas con firma de error.

![Estaciones IDEAM](01-contexto-ideam.png)

## 2. Territorio: la cuenca del río Pamplonita

**Territorio → «Cuenca del río Pamplonita» → «Usar área y Tc (Témez) en Escorrentía»**

La cuenca se delimita con D8 sobre el DSM Copernicus GLO-30 acondicionado (relleno de depresiones y quema de cauces IGAC). Sus parámetros principales:

| Parámetro | Valor |
|---|---|
| Área | 44,1 km² |
| Compacidad Kc | 1,42 |
| Orden de Strahler | 4 (146 cauces) |
| Cauce principal | 12,2 km, pendiente del 13,1 % |
| Tc (Témez) | 177 min |

El botón lleva el área y el Tc al módulo de escorrentía.

![Cuenca del Pamplonita](02-territorio-cuenca.png)

## 3. Precipitación: el evento observado

**Precipitación**

Al abrir el módulo se carga solo el día con más estaciones válidas: el **18 de septiembre de 2019**. Ese día tienen el año completo cinco estaciones, que registraron:

| Estación | Lámina del día (mm) |
|---|---|
| Universidad de Pamplona | 36,9 |
| Mutiscua | 30,4 |
| Puente López | 30,2 |
| Puente Capira | 38,9 |
| Cucutilla | 35,3 |

Labateca y Chinácota no tienen ese año completo y quedan fuera, con nota.

El hietograma de 10 min de la estación de la ciudad muestra la forma del evento:

- 36,6 de los 36,9 mm cayeron entre las 18:00 y las 24:00;
- el máximo fue de 3,1 mm en 10 min (18,6 mm/h).

![Evento observado](03-precipitacion-evento.png)

**Lluvia media sobre la cuenca.** Toda la cuenca del Pamplonita queda dentro del polígono de Thiessen de la estación Universidad de Pamplona, que es la más cercana. Por eso Thiessen da 36,9 mm. El promedio aritmético y las isoyetas (IDW, potencia 2) dan valores cercanos.

![Comparación de métodos](04-precipitacion-metodos.png)
![Polígonos de Thiessen](05-mapa-thiessen.png)

**¿Qué tan raro fue?** Se comparó con la IDF indicativa de la estación (sección 5):

- en 6 h cayeron 36,6 mm (6,1 mm/h), por debajo de la curva de T = 2 años (7,3 mm/h);
- en 1 h cayeron 9,4 mm (9,4 mm/h), también por debajo de T = 2 años (25,8 mm/h).

Fue una lluvia **frecuente, larga y de baja intensidad**, coherente en toda la región (30 a 39 mm en las cinco estaciones). No fue un aguacero extremo. El ejemplo lo usa por ser el día mejor medido, no por su rareza.

## 4. Escorrentía del evento observado

**Escorrentía** (con «Usar lluvia» de Thiessen, D = 360 min, hietograma **triangular** r = 0,5)

| Resultado | Racional | SCS-CN |
|---|---|---|
| Lámina escurrida | 17,16 mm (47 %) | 4,00 mm (11 %) |
| Caudal pico | 35,10 m³/s | 14,76 m³/s (hidrograma, a los 383 min) |
| Volumen | 758 257 m³ | 176 920 m³ |

Cómo leer los resultados:

- **Método racional.** La plataforma advierte que 44 km² está fuera de su rango de aplicación (< 0,8 km²). Además, la intensidad media de 6 h no es la intensidad a Tc. Se muestra como referencia.
- **SCS-CN.** Es el método adecuado a esta escala. Con la condición de humedad AMC II, solo el 11 % de la lluvia escurre: una lluvia larga y suave se infiltra casi toda.
- **Hidrograma.** Resulta de convolucionar el hietograma triangular con el hidrograma unitario adimensional NRCS.

![Escorrentía del evento](06-escorrentia-evento.png)

## 5. Entregables del escenario observado

**Resultados y exportación → Exportación integral (Completa)**

Los tres archivos llevan el mismo identificador de escenario y salen de la misma instantánea del servidor.

- [Memoria de cálculo PDF](memoria-evento-2019-09-18.pdf): ecuaciones con sustitución numérica, fuentes y créditos.
- [Excel completo](evento-2019-09-18.xlsx): 16 hojas.
- [Paquete ZIP](paquete-evento-2019-09-18.zip): Excel, PDF, JSON, CSV, GeoJSON, GeoPackage, GeoTIFF y `metadata.json` con SHA-256.

En los tres, la procedencia dice «Lluvia observada IDEAM del 2019-09-18».

![Exportación](07-exportacion.png)

## 6. Tormenta de diseño con la IDF IDEAM

**Escorrentía → Distribución temporal «Bloques alternos · IDF» → «Usar IDF ajustada a la estación Universidad de Pamplona (IDEAM)»**, con T = 10 años y D = 180 min.

La curva es i = 1269,87 · T^0,1523 / (t + 26,0)^0,8809, con R² = 0,980. Se obtuvo con Gumbel sobre los máximos anuales de 2016 a 2020. Es **indicativa**: con 5 años no reemplaza la IDF oficial del IDEAM que exige la Resolución 0330 de 2017.

Para T = 10 años y D = 180 min, la curva da i(D) = 16,5 mm/h, es decir P = 49,5 mm en bloques alternos. Para el método racional, i(Tc = 177 min) = 16,7 mm/h.

| Resultado | Racional | SCS-CN |
|---|---|---|
| Lámina escurrida | 23,03 mm (47 %) | 9,38 mm (19 %) |
| Caudal pico | 95,5 m³/s (fuera de rango de área) | 40,61 m³/s (hidrograma, a los 248 min) |
| Volumen | 1 017 791 m³ | 414 447 m³ |

Comparado con el evento observado, el caudal pico SCS-CN se multiplica por unas 2,8 veces (de 14,8 a 40,6 m³/s) con solo un 34 % más de lluvia. La razón es que la lámina efectiva crece mucho más que la lluvia: SCS-CN no es lineal, porque una vez satisfecha la abstracción inicial cada milímetro adicional escurre en mayor proporción.

![Tormenta de diseño con la IDF IDEAM](08-escorrentia-diseno-idf.png)

## 7. Ciudad 3D: toda la zona

**Ciudad 3D → «Simular lluvia» → Iniciar** (dominio «Toda la zona», malla de 30 m y 600 × 600 celdas)

El visor toma la tormenta de diseño del escenario. Sobre la malla calcula:

- el exceso SCS-CN, celda a celda, según la cobertura;
- el tránsito por una cascada de embalses lineales sobre las direcciones D8.

El color indica la intensidad de escorrentía y la profundidad equivalente en cada celda. Los cauces IGAC se ven atenuados bajo la lámina.

Es una visualización hidrológica: no resuelve ecuaciones de aguas someras y no delimita manchas de inundación.

Las capturas se tomaron a los 200 min de los 544 del evento, en la fase de «vaciado de la red», después de que terminaran los 180 min de lluvia. El caudal de tránsito por celda (escala logarítmica, 1·10⁻⁴ a 617 m³/s) se concentra en el río Pamplonita y sus afluentes al atravesar la cabecera urbana. Las laderas ya drenaron.

![Ciudad 3D, toda la zona, con el panel de simulación](09-ciudad3d-zona.png)
![Ciudad 3D, caudal de tránsito a los 200 min](10-ciudad3d-zona-sin-panel.png)

## 8. Cómo repetirlo

1. Abra la plataforma y vaya a **Territorio**. Pulse «Usar área y Tc (Témez) en Escorrentía».
2. Abra **Precipitación**: el evento del 2019-09-18 se carga solo. Puede elegir otro de los 20 días de mayor lluvia en el selector. En la tarjeta «Thiessen», pulse «Usar lluvia».
3. En **Escorrentía**, ponga Duración = 360 min y elija la distribución «Triangular».
4. En **Resultados y exportación**, descargue el PDF, el Excel o el ZIP.
5. Para el diseño: en **Escorrentía**, elija «Bloques alternos · IDF», pulse «Usar IDF ajustada…» y ponga D = 180 min.
6. En **Ciudad 3D**, abra «Simular lluvia» y pulse «Iniciar».

## Fuentes

- IDEAM. Precipitación, registros de 10 min. datos.gov.co, conjunto `s54a-sgyg`, CC BY-SA 4.0.
- Copernicus DEM GLO-30 © DLR e.V. 2010-2014 y © Airbus 2014-2018; IGAC, cartografía 1:1000 y 1:25 000; ESA WorldCover 2021.
- Chow, Maidment y Mays (1988), *Applied Hydrology*: Gumbel §12.2, bloques alternos §14.4. Yen y Chow (1980), hietograma triangular. USDA-NRCS NEH 630, caps. 9, 10, 15 y 16.
- MVCT (2017). Resolución 0330 (RAS).
- Software desarrollado con asistencia de IA: OpenAI Codex, Google Antigravity y Claude (Anthropic, mediante Claude Code).
