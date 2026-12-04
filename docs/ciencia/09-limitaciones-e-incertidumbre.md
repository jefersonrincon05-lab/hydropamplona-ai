# 9. Limitaciones y fuentes de incertidumbre

## 9.1 Clasificación

| Fuente | Ejemplos en Pamplona | Magnitud típica | Cómo comunicarla |
| --- | --- | --- | --- |
| **Lluvia (entrada)** | 3 estaciones agrupadas cerca de la cabecera; gradiente orográfico de más de 2000 m; IDF no verificadas | Suele dominar la incertidumbre del caudal en cuencas de montaña | Rango por método de interpolación; sensibilidad a P ± 20 % |
| **Terreno** | DSM de 30 m con edificios y vegetación; 1578 depresiones; datum EGM2008 | Áreas de cuenca truncadas (A-01); pendientes urbanas sesgadas | Indicar DSM/DTM, acondicionamiento y celdas modificadas |
| **Parámetros** | CN sin grupo de suelo local; C y n tabulados; Tc empírico | El CN domina la lámina en eventos moderados. Las fórmulas de Tc difieren en factores de 2 a 5 | Rangos de parámetros; Monte Carlo |
| **Estructura del modelo** | Racional fuera de rango; CN compuesto (A-03); HU con un bloque (A-04); D8 sin dispersión; inercial con Fr > 1 | Sesgos sistemáticos | Declarar el nivel y las hipótesis |
| **Numérica** | Δt, Δx, umbral seco/mojado, ε del relleno | Pequeña si se verifica | Balance de masa y prueba de convergencia |
| **Datos de validación** | Sin aforos ni registros de inundación | Impide cuantificar el error real | Etiqueta «no validado» |
| **Cambio en el tiempo** | Urbanización; cambio de cobertura desde 2021; variabilidad climática (ENSO) | Escenarios desactualizados | Fecha de cada capa |

## 9.2 Limitaciones específicas actuales
1. ~~La delimitación D8 sin acondicionar trunca las cuencas reales (A-01).~~ Corregido con relleno y quema de cauces ([13](13-acondicionamiento-y-terreno-urbano.md)). La profundidad de quema es un parámetro de método, y las mesetas rellenas con ε generan tramos rectos artificiales.
2. Los parámetros precargados (C = 0,45; CN = 75; fracciones del 20 % y 30 %) son didácticos, no locales.
3. El área de 0,6 km² del escenario ilustrativo no corresponde a una cuenca delimitada.
4. Los modelos de IA aprenden la fórmula SCS-CN sintética: miden emulación, no predicción.
5. No hay red de alcantarillado, sumideros ni estructuras (puentes, alcantarillas, canales).
6. No se representan flujos de detritos, transporte de sedimentos ni deslizamientos, aunque son relevantes en avenidas torrenciales andinas.

## 9.3 Balance de masa como control de calidad
Toda simulación reporta lluvia, pérdidas, salida, almacenamiento y residuo ([02 §25](02-ecuaciones-y-unidades.md)). Un residuo fuera de tolerancia invalida el resultado y se muestra como error, no como advertencia.

## 9.4 Lenguaje en la interfaz
- Decir «lámina de escorrentía estimada» y no «inundación».
- Decir «área contribuyente topográfica» y no «zona inundable».
- Decir «escenario ilustrativo, parámetros no calibrados» cuando corresponda.
- Decir «aproximación del modelo físico entrenada con datos sintéticos» para la IA.
- No mostrar cifras con más precisión que la incertidumbre: caudales con 2–3 cifras significativas.

## 9.5 Análisis de sensibilidad recomendado
- **Índices de Sobol o Morris** sobre CN, n, lluvia, Tc y fracción impermeable, para un evento de referencia.
- **Monte Carlo** con distribuciones documentadas de los parámetros, que produce bandas del 5–95 % en los hidrogramas.
- **Comparación entre métodos** (Thiessen, IDW, isoyetas): su dispersión es una medida mínima de la incertidumbre de la lluvia areal.
