# Metodología hidrológica

La [metodología implementada](metodologia_hidrologica.md) y los [contratos de API](contratos_api.md) describen el motor de fase 1, el balance y la generación de escorrentía por intervalos.

## Área de estudio y precipitación

La geometría de entrada es un Polygon o MultiPolygon válido en WGS 84 (longitud, latitud), con huecos válidos cuando corresponda. Se reproyecta a una azimutal equivalente de Lambert centrada en la geometría. Las áreas se calculan en metros cuadrados y se expresan en km². Esta proyección conserva área y aproxima las distancias en el área local. Para trabajo de ingeniería se requiere una delimitación de cuenca verificada.

- Promedio aritmético: suma de las lluvias puntuales dividida por el número de estaciones seleccionadas.
- Thiessen: se divide el plano por la distancia a las estaciones y se recortan las regiones con la cuenca. Cada estación aporta P × Aᵢ/A. La suma de áreas y pesos se comprueba respecto de la geometría de entrada. Es válido incluir estaciones exteriores cercanas.
- Isoyetas: interpolación inversa a la distancia (IDW) en los nodos de una malla. Se divide la malla en triángulos para interpolar linealmente dentro de cada uno y calcular el área recortada entre niveles consecutivos. La precipitación por franja se representa mediante el punto medio de los niveles de lluvia. Se pondera por el área de las franjas. El exponente, la resolución y la equidistancia influyen en el resultado. Refinar estos parámetros y contrastar con estaciones independientes antes de adoptar el resultado.
- Los registros deben representar las mismas fechas, intervalos y unidades. La lluvia total de un escenario uniforme es \(P=iD\), usando D en horas. Cuando se introduce una lámina independiente, su intensidad media puede diferir de la intensidad de diseño para el método racional. Un hietograma muestra el orden temporal de los incrementos y sus duraciones.

## Métodos de escorrentía

- Racional: \(Q_p=C i A/3.6\) con \(i\) en mm/h y \(A\) en km². El resultado es m³/s. Es una aproximación de pico para cuencas pequeñas y lluvia de diseño espacialmente uniforme. La aplicación señala cuando se alcanza el umbral orientativo de 0,8 km² citado en HEC-22. Utilizar una intensidad representativa del tiempo de concentración. Una duración inferior a ese tiempo invalida la hipótesis de contribución de toda la cuenca. La lámina \(CP\) se usa como aproximación de evento para estimar el volumen y \((1-C)P\) agrupa las pérdidas.
- SCS-CN: \(S=25400/CN-254\) mm, \(I_a=\lambda S\) con λ inicial de 0,20, \(P_e=0\) para \(P≤I_a\), y \(P_e=(P-I_a)^2/(P-I_a+S)\) en caso contrario. La retención posterior se calcula con \(S(P-I_a)/(P-I_a+S)\) si \(P>I_a\). La abstracción efectiva es \(\min(P,I_a)\). El volumen (m³) es \(1000P_e A\). El balance informa el residuo entre lluvia, escorrentía y pérdidas calculadas. La abstracción y la retención son pérdidas conceptuales agrupadas. [Ecuaciones y balances](ecuaciones.md)
- Pico condicional SCS: la aproximación de hidrograma unitario usa \(T_p=D/2+0.6T_c\) en horas y \(Q_p=0.208 A P_e/T_p\) en m³/s. Se requiere duración del bloque efectivo y tiempo de concentración suministrados. Usar la duración total de la tormenta como bloque efectivo es una aproximación. Sin esos datos solo se estima lámina y volumen.
- Humedad antecedente: el CN en condición normal se ajusta con las ecuaciones empíricas de SWAT para condición seca o húmeda antes de estimar la retención. La clasificación se provee como dato de entrada.
- Composición por área: las fracciones impermeable y vegetal reciben su propio C y CN; el resto recibe los valores base. Los parámetros precargados son didácticos y requieren selección sustentada en uso del suelo, grupo hidrológico, cobertura y condiciones locales. El CN compuesto es una simplificación. Para usos muy heterogéneos conviene calcular por subáreas.

## Terreno y aprendizaje

D8 usa el vecino descendente de mayor gradiente según la distancia entre centros. La acumulación representa número de celdas contribuyentes, incluida la celda actual. Antes de D8 el DEM se acondiciona: en los terrenos integrados se queman los cauces IGAC (5 m en el DSM del municipio, 2 m en el DTM de la cabecera) y después se rellenan las depresiones con *priority-flood* + ε (Barnes, Lehman y Mulla, 2014), de modo que solo el borde de la grilla y las celdas junto a NoData son salidas. Con `acondicionar=false` la API reproduce el D8 sin acondicionar. Detalles y sensibilidad en `docs/ciencia/13-acondicionamiento-y-terreno-urbano.md`. La animación comunica el sentido de los enlaces calculados. Carece de velocidad física, tiempo de viaje, calado y propagación hidráulica. No sustenta pronósticos de inundación.

La delimitación recorre la red D8 en sentido inverso desde la celda que contiene el punto elegido. Se informa el centro de la celda y el desplazamiento respecto del punto original. El área se calcula con la resolución métrica del DEM y el número de celdas contribuyentes. El resultado se exporta a WGS 84. Si alcanza el borde de la grilla o de una zona sin datos, el área puede estar incompleta. El DSM municipal incluye vegetación e infraestructura y el DTM de la cabecera se deriva de las curvas de nivel del IGAC. Contrastar los resultados con cartografía y observaciones antes de utilizar límites para ingeniería. [GRASS: delimitación desde un punto de salida](https://grass.osgeo.org/grass-stable/manuals/r.water.outlet.html)

La comparación espacial calcula alternativa menos base sobre la misma cuenca. Con zonas de Thiessen, conserva el patrón relativo de lluvia y lo escala a la precipitación media indicada en cada escenario. Cuando no hay un patrón disponible se usa lluvia uniforme. Para cada zona se calculan láminas, pérdidas y volumen. Las láminas de cuenca se ponderan por área y el volumen total suma las contribuciones. Cada escenario aplica un C y un CN efectivos comunes. Los mapas describen generación de escorrentía en la superficie. El cálculo espacial carece de tránsito y no combina caudales máximos de las zonas.

Los modelos experimentales se ajustan y evalúan sobre muestras sintéticas separadas de reproducibilidad definida. MAE y RMSE se expresan en mm de escorrentía y R² es adimensional. Las métricas solo caracterizan la reproducción de la función de referencia en ese conjunto. Hace falta una evaluación con eventos observados independientes para uso predictivo.

## Referencias

- Thiessen, A. H. (1911). *Precipitation averages for large areas*. Monthly Weather Review, 39(7), 1082–1089. DOI: 10.1175/1520-0493(1911)39<1082b:PAFLA>2.0.CO;2.
- Shepard, D. (1968). *A two-dimensional interpolation function for irregularly-spaced data*. ACM. [DOI](https://doi.org/10.1145/800186.810616).
- USDA Soil Conservation Service (1986). *Urban Hydrology for Small Watersheds*, Technical Release 55, capítulo 2. [Biblioteca NRCS](https://www.hydrocad.net/pdf/TR-55%20Manual.pdf).
- USDA NRCS (2007). *National Engineering Handbook*, parte 630, capítulo 16, *Hydrographs*. [Capítulo 16](https://directives.nrcs.usda.gov/sites/default/files2/1712930620/7303.pdf).
- Neitsch, S. L. et al. (2011). *Soil and Water Assessment Tool Theoretical Documentation, Version 2009*, sección 2:1.1. [Manual SWAT](https://swat.tamu.edu/media/99192/swat2009-theory.pdf#page=126).
- FHWA (2024). *Urban Drainage Design Manual*, HEC-22, cuarta edición. [Publicación](https://www.fhwa.dot.gov/engineering/hydraulics/pubs/hif24006.pdf).
- O'Callaghan, J. F. y Mark, D. M. (1984). *The extraction of drainage networks from digital elevation data*. [DOI](https://doi.org/10.1016/S0734-189X(84)80011-0).
