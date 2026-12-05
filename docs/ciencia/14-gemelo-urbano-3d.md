# 14. Gemelo urbano 3D de Pamplona: auditoría cartográfica, terreno y visor

Este capítulo documenta la primera entrega de la reconstrucción tridimensional de la cabecera: qué datos la respaldan, cómo se verificó el terreno, qué se muestra y qué es un supuesto. El visor está en la página **Ciudad 3D**. Los datos los genera `data/preparar_ciudad3d.py` y quedan en `data/ciudad3d/`.

## 14.1 Auditoría de la cartografía IGAC 1:1000 (Carto1000_54518000, entrega 2025-04-29)

| Capa | Entidades | Uso en el modelo | Observación |
|---|---:|---|---|
| CNivel | 3013 curvas, intervalo 1 m | DTM por TIN (capítulo 13) | Única fuente altimétrica fina; sin datum vertical declarado |
| Constr_R | 4281 polígonos | Edificaciones extruidas (4148 dentro del DTM y válidas) | **Sin altura ni número de pisos.** CTipo 1/2; CDescrip «Tanque» (90), «Monumento» (3). Muchos polígonos agrupan construcciones contiguas: un bloque del centro mide 10 364 m² |
| Constr_P | 351 puntos | No usada | Construcciones puntuales sin huella |
| Via | 2838 ejes (VTipo 6/7) | Textura (eje de vía) | Sin ancho; no se infiere ancho de calzada |
| LVia | 858 líneas, 207,6 km | Textura (borde de vía) | Bordes reales de calzada: el espacio de calle se ve entre bordes, no se dibuja con un ancho supuesto |
| Drenaj_R | 12 polígonos | Textura (agua) y quema del DEM | Río Pamplonita, Q. El Escorial, Q. Monteadentro |
| Drenaj_L | 485 líneas | Textura y quema del DEM | Mayoría cárcavas de ladera |
| DAgua_R | 60 polígonos | Textura (agua) | Depósitos y cuerpos de agua |
| Bosque | 5425 polígonos, 1,67 km² | Textura; los 4606 menores de 150 m² se muestran además como copas simbólicas | No es un inventario de árboles: la copa usa el radio equivalente del polígono |
| ZVerde / ZDura | 34 / 1417 | Textura | |
| Muro | 6608 líneas | Textura | Sin altura |
| Puente_L | 245 líneas | Textura | Sin tablero 3D (no hay cota de tablero) |
| NGeogr | 679 nombres | Etiquetas | Calles, barrios, cauces, instituciones |
| Tuberi | 21 líneas, 0,5 km | No usada | **No es un inventario de alcantarillado** |
| Cerca, PDistr, TSPubl | 3455 / 4208 / 1439 | No usadas | Redes y mobiliario sin relevancia para el relieve |
| LDTerr, MRTerr, DAgua_L/P | 0 | — | Capas vacías en la entrega |

No se publican datos prediales (Predial_Rural, predios de CORPONOR) ni capas del PBOT 2015. Los identificadores `CIdentif` se omiten.

## 14.2 Terreno

**DTM urbano.** TIN lineal de las curvas de 1 m a 2 m de celda, promediado a 4 m para el visor (925 × 1115 celdas, codificación al centímetro). La validación cruzada del capítulo 13 (retirando las curvas con cota ≡ 2 mód 5) dio RMSE 0,317 m para el TIN lineal frente a 0,510 m para Clough-Tocher (error máximo 30 m por sobreoscilación). En una ventana de 1,2 km, el RMSE crece con la celda: 1 m 0,427; 2 m 0,437; 4 m 0,473; 5 m 0,496; 10 m 0,651; 30 m 1,316 m. Se usan 2 m para el análisis y 4 m para la visualización: a 4 m el error es 2,8 veces menor que a 30 m.

**Entorno regional.** Copernicus GLO-30 (DSM, EGM2008) en una ventana de 18 × 18 km a 30 m. Para empalmarlo con el DTM se restaron 2,64 m: la mediana de DSM − DTM en 2172 celdas de traslape sin arbolado ni construcción según WorldCover. Es una alineación visual, no una transformación entre datums. El DSM incluye vegetación y edificios. Donde existe el DTM urbano, el visor hunde la malla regional 2 m bajo él para que no lo tape.

**Datum vertical.** El paquete IGAC no lo declara. Las cotas se muestran tal como vienen y se rotulan «sin datum vertical declarado». [verificar con el IGAC]

## 14.3 Coberturas y texturas

La textura urbana (1,25 m/píxel) combina WorldCover 2021 de fondo con las capas IGAC quemadas en este orden: bosque, zona verde, zona dura, huellas, agua, drenaje sencillo, eje de vía, borde de vía, muro y puente. La regional es WorldCover a 10 m. Los colores son de clase, no fotografías. Por eso el modo «Realista» es una representación cartográfica, no una ortoimagen.

## 14.4 Edificaciones y alturas

Cada huella se extruye desde 1 m bajo la cota mínima del terreno en su contorno (`z0`) hasta la cota máxima (`z1`) más una **altura estimada**. Por defecto son 6 m, ajustables con un control deslizante. El usuario puede asignar una altura a cada edificación. Ninguna altura es una medición. La leyenda informa: «Alturas verificadas: 0 de 4148» y cuántas asignó el usuario, que se guardan solo en su navegador.

Para obtener alturas medidas haría falta un DSM fotogramétrico o LiDAR del IGAC, levantamiento de pisos en campo o catastro con número de pisos. Ninguna de estas fuentes está hoy en el proyecto.

## 14.5 Visor

| Función | Implementación | Respaldo |
|---|---|---|
| Navegación aérea | MapControls (paneo, rotación, zoom al cursor) con la cámara siempre sobre el terreno | — |
| Recorrido peatonal | W A S D y arrastre para mirar; el ojo va a 1,7 m sobre el DTM | DTM 4 m |
| 2D / 3D | Vista cenital con rotación bloqueada | — |
| Modos visuales | Realista (cobertura), Topográfico (hipsometría y curvas cada 5 m, maestras cada 25 m, en GPU), Hidrológico (cobertura atenuada, agua resaltada y red D8) | DTM y textura |
| Consulta | Edificación: CTipo, área, cotas, altura asignada. Terreno: cota, fuente, EPSG:9377, WGS84 y nombre cercano | — |
| Medición | Distancia horizontal y sobre el terreno, desnivel, pendiente media, área planimétrica y perímetro | DTM 4 m (DSM 30 m fuera) |
| Perfiles | Perfil longitudinal o transversal muestreado cada 2 m | Ídem |
| Cuenca | «Delimitar cuenca aquí» llama a `/api/terrain/catchment?fuente=cabecera` (D8 sobre el DTM acondicionado). «Usar en escorrentía» lleva el área al cálculo | Capítulo 13 |
| Coordenadas | Lectura con el cursor por intersección rayo-altura (avance adaptativo y bisección) | Ajuste afín lon/lat ↔ local con error máximo de 1,8 m en 18 km |
| Ayudas | Brújula (clic: norte arriba), barra de escala, leyenda por modo, créditos, sombras con sol fijo ilustrativo, exageración vertical | — |
| Versión | `/api/version`: commit, fecha de compilación, plataforma y estado del motor científico | build-info.json (Docker) o variables de la plataforma |

La red D8 es área contribuyente topográfica. **No es un modelo hidráulico ni muestra inundación.** El visor no anima agua ni lluvia en esta fase.

### Simulación en el mapa 2D y animación de la red D8

- **Mapa hidrológico (2D), «Simular lluvia en el mapa».** Usa el mismo motor que Ciudad 3D: exceso SCS-CN por cobertura calculado en el servidor (`/api/simulacion/lluvia`) y tránsito por depósitos lineales sobre la malla D8 de 8 m (`rainsim.ts`). La precipitación acumulada, la duración y la humedad previa salen del panel «Parámetros», y la simulación se recalcula cuando cambian. El método racional, su coeficiente C y el CN del panel no intervienen: cada celda usa el CN de su cobertura. El color es el caudal que pasa por cada celda, no una lámina de inundación. El simulador admite de 0,1 a 500 mm y de 5 a 1440 min; fuera de ese rango se recorta y se avisa.
- **«Animar flujo» (relieve 3D y mapa 2D).** Partículas que recorren los tramos D8 encadenados (celda → receptora) en el sentido del drenaje. Su rapidez es constante e ilustrativa: no representa caudal, velocidad ni profundidad.

## 14.6 Limitaciones

- Los techos son planos y las alturas, supuestas. La silueta urbana no es fiel en altura.
- Los polígonos de Constr_R a menudo agrupan varias construcciones: la selección es por polígono, no por predio ni edificio.
- Puentes, muros y bordillos aparecen solo en la textura, sin volumen. El DTM por TIN tampoco representa bordillos ni cunetas (capítulo 12).
- La textura de 1,25 m se ve borrosa a nivel de calle.
- La cobertura WorldCover (10 m) llena los espacios entre capas IGAC. En la cabecera, la clase «área construida» corresponde sobre todo a calles y patios.
- Rendimiento: la malla urbana tiene ≈ 1 millón de vértices. En equipos sin GPU dedicada, la primera carga puede tardar unos segundos.

## 14.7 Reproducción

```sh
python data/preparar_terreno_urbano.py /ruta/Carto1000_54518000_20250429_shp
python data/preparar_ciudad3d.py /ruta/Carto1000_54518000_20250429_shp
python -m pytest -q tests/test_ciudad3d.py
```
