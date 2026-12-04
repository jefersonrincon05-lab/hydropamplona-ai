# 3. Condiciones de aplicación

Cada método se usa solo dentro de sus hipótesis. Si una entrada sale del rango, la plataforma advierte o bloquea; nunca calcula en silencio.

## 3.1 Promedio aritmético
- **Hipótesis:** estaciones distribuidas de forma uniforme y relieve suave.
- **No usar:** con estaciones agrupadas (el caso de Pamplona, A-06) o con gradiente orográfico marcado.

## 3.2 Thiessen
- **Hipótesis:** la lluvia de un punto se representa por la estación más cercana. No considera la orografía.
- **Requisitos:** las estaciones registran el mismo evento y el mismo intervalo, y las distancias se miden en una proyección métrica.
- **No usar:** para eventos convectivos muy localizados con red rala, salvo como referencia comparativa.

## 3.3 Isoyetas
- **Hipótesis:** las curvas de igual lluvia representan el campo real. Si se trazan a mano, incorporan el criterio del hidrólogo sobre el relieve.
- **Sensibilidad:** al intervalo, a la malla y al interpolador. La plataforma usa IDW y el punto medio de cada franja.
- **No usar:** como «más exacto» por defecto con 3 estaciones. Su ventaja depende de la información que se añada.

## 3.4 IDW
- **Hipótesis:** la influencia decrece con la distancia, sin modelo estadístico.
- **Limitaciones:** produce «ojos de buey» alrededor de las estaciones, no extrapola por encima del máximo observado y no da incertidumbre.
- **Recomendación:** exponente de 1 a 3, con prueba de sensibilidad.

## 3.5 Kriging
- **Hipótesis:** estacionariedad de segundo orden (o intrínseca) y un semivariograma estimable.
- **Requisito práctico:** muchas parejas de puntos por clase de distancia. Con menos de unas decenas de estaciones el variograma experimental no es estimable de forma fiable. Webster y Oliver (1992) recomiendan del orden de 100 o más datos.
- **Para Pamplona:** no aplicable solo con estaciones locales. Usar KED con elevación o lluvia satelital, una red regional ampliada o un variograma regional documentado.

## 3.6 Método racional
- **Hipótesis:** lluvia uniforme en el espacio y el tiempo, duración ≥ Tc, el período de retorno del caudal igual al de la lluvia, y C constante durante el evento.
- **Área:** < 80 ha (0,8 km²) en el artículo 135 del RAS para colectores y canales pluviales. HEC-22 da un umbral de referencia equivalente para cuencas pequeñas. El Manual de Drenaje para Carreteras del INVÍAS admite hasta 2,5 km² para carreteras. [Verificación de fuentes y alcance](../validacion.md)
- **No usar:** para hidrogramas, volúmenes de detención, cuencas rurales grandes de montaña ni la cuenca del Pamplonita.
- **C:** depende de T según los manuales. Algunos aumentan C para T ≥ 25 años, con C·Cf ≤ 1 en HEC-22.

## 3.7 SCS-CN
- **Hipótesis:** proporcionalidad Fa/S = Pe/(P − Ia), un CN representativo de suelo, cobertura y humedad antecedente, y eventos de lluvia diaria. Fue calibrado con cuencas agrícolas pequeñas de Estados Unidos.
- **Limitaciones:** no describe la tasa de infiltración, no es sensible a la intensidad dentro del evento y tiene un sesgo conocido para P pequeñas con λ = 0,2 (Hawkins et al., 2009).
- **Rango:** CN de 30 a 100. Para lluvias menores que Ia, Pe = 0.
- **No usar:** con CN tabulados importados sin justificar el grupo hidrológico de suelo (A, B, C, D) local, ni para estimar infiltración instantánea.
- **Humedad antecedente:** la plataforma usa las ecuaciones de SWAT. NEH 630, capítulo 10, presenta la variabilidad como un rango probabilístico; el usuario debe saber cuál se aplica.

## 3.8 Horton
- **Hipótesis:** suministro de agua siempre superior a la capacidad de infiltración, y suelo homogéneo.
- **Parámetros:** se calibran con infiltrómetro. Son muy variables.
- **No usar:** sin datos de campo o rangos de referencia citados.

## 3.9 Green-Ampt
- **Hipótesis:** suelo homogéneo y profundo, humedad inicial uniforme, frente en pistón y encharcamiento superficial despreciable.
- **Limitaciones:** suelos estratificados, macroporos y suelos andinos volcánicos o con alto contenido de materia orgánica fuera de las tablas de Rawls.
- **Requisito:** textura del suelo, por ejemplo del IGAC o de SoilGrids **[verificar disponibilidad para Norte de Santander]**.

## 3.10 Tiempo de concentración
| Fórmula | Origen y rango | Advertencia para Pamplona |
| --- | --- | --- |
| Kirpich | 7 cuencas rurales de Tennessee, ≈ 0,5–45 ha y pendientes ≈ 3–10 % **[verificar]** | Las laderas de Pamplona (mediana de 25,7°, ≈ 48 %) quedan fuera del rango |
| Témez | Cuencas españolas naturales, hasta ≈ 3000 km² **[verificar]** | Uso frecuente en Colombia. Contrastar |
| California | Cuencas de montaña pequeñas | Equivale a Kirpich con otras unidades **[verificar]** |
| Giandotti | Cuencas italianas medianas y grandes (> 170 km² en el estudio original **[verificar]**) | Sobrestima en cuencas pequeñas |
| Retardo SCS | Cuencas agrícolas < 8 km² **[verificar]** | Requiere CN |
| Velocidades TR-55 | Tramo laminar ≤ 100 ft (30 m) | El más físico. Requiere n por tramo |

Regla: se reportan al menos tres estimaciones con su dispersión, y el valor adoptado se justifica.

## 3.11 Hidrograma unitario SCS
- **Hipótesis:** linealidad, invariancia, forma adimensional fija y exceso uniforme dentro de cada bloque D.
- **Discretización:** D pequeño frente a Tp. Referencia NEH 630, capítulo 16: D ≈ 0,133 Tc, y no mayor que ≈ 0,25 Tp **[verificar cifras]**.
- **Factor de pico 484 (0,208):** típico. Las cuencas planas o pantanosas usan valores menores. No se modifica sin justificación.

## 3.12 Normativa colombiana: drenaje pluvial urbano
- **Resolución 0330 de 2017 (MVCT), RAS.** El artículo 135 del texto publicado por la CRA establece área de drenaje inferior a 80 ha para emplear el racional en colectores y canales pluviales. La Tabla 16 contiene los períodos mínimos por tipo de tramo y área tributaria. [Texto publicado por la CRA](https://normas.cra.gov.co/gestor/docs/resolucion_minviviendact_0330_2017.htm)
- **Resolución 0799 de 2021.** Modifica la 0330 de 2017. El compilado consultado conserva el texto del artículo 135. El código entrega criterios de aplicación físicos y deja la selección del período de retorno al diseño documentado. [Portal oficial del RAS](https://minvivienda.gov.co/viceministerio-de-agua-y-saneamiento-basico-reglamento-tecnico-sector-reglamento-tecnico-del-sector-de-agua-potable-y-saneamiento-basico-ras)

## 3.13 Manning
- **Hipótesis:** flujo turbulento rugoso, uniforme o gradualmente variado, y n constante.
- **Limitaciones:** en láminas muy delgadas (flujo laminar en ladera) n deja de ser constante; TR-55 usa valores específicos de n para el flujo laminar. En cauces de montaña con bloques, n varía con la sumergencia relativa.

## 3.14 Continuidad y cantidad de movimiento
Siempre válidas a escala continua. La validez depende de la discretización y de las hipótesis de cierre (fricción, presión hidrostática).

## 3.15 Saint-Venant 1D
- **Hipótesis:** flujo unidimensional, presión hidrostática, pendiente pequeña (θ < ~10°) y lecho fijo.
- **No usar:** en flujos de detritos o lodo (reología no newtoniana), ni con pendientes muy altas sin corrección por la componente de la gravedad.

## 3.16 Aguas someras 2D
- **Hipótesis:** profundidad pequeña frente a la escala horizontal y presión hidrostática.
- **Requisitos:** DEM con la resolución de los elementos que controlan el flujo. En calles, bordillos de 0,15–0,20 m y anchos de 6–10 m exigen celdas de 1–2 m.
- **No usar:** sin datos de terreno adecuados ni condiciones de borde documentadas.

## 3.17 Aproximación inercial local
- **Hipótesis:** advección despreciable. Funciona bien en flujos subcríticos y gradualmente variados.
- **Limitación documentada:** se vuelve inestable o imprecisa para Fr > 1 y pendientes fuertes (de Almeida y Bates, 2013). Es crítica en las laderas de Pamplona. Exige un paso de tiempo reducido y una evaluación caso a caso.

## 3.18 Onda cinemática
- **Criterio de aplicabilidad (Woolhiser y Liggett, 1967):** $k = S_0 L/(h_0 Fr_0^2) > 10$ o 20 **[verificar umbral]**.
- **Útil:** en laderas empinadas, coherente con Pamplona.
- **No representa:** remansos, almacenamiento en zonas planas, flujo contrapendiente ni confluencias con remanso. Las ondas cinemáticas se empinan y forman choques, que deben tratarse numéricamente.

## 3.19 Onda difusiva
- **Válida:** cuando la inercia es despreciable frente a la presión y la fricción, en llanuras de inundación y zonas urbanas planas.
- **Limitación:** paso de tiempo restrictivo, $\Delta t \propto \Delta x^2$, en zonas planas con poca profundidad.

## 3.20 D8, D∞ y MFD
- **D8:** dispersión nula, con artefactos de flujo en direcciones paralelas en laderas planares. Adecuado para redes de cauces y delimitación.
- **D∞ y MFD:** representan la divergencia en laderas. Mejores para índices de humedad y áreas específicas en ladera.
- **Todos:** requieren un DEM acondicionado (A-01). En la ciudad, con un DSM de 30 m, no resuelven calles ni la red de alcantarillado.

## 3.21 Acumulación de flujo
Es una medida topográfica. Con pesos de exceso de lluvia representa el estado estacionario, no un hidrograma. Nunca se convierte en profundidad.

## 3.22 Delimitación automática
- **Requisitos:** DEM acondicionado, salida ajustada a la red, y dominio que contenga toda la cuenca, sin tocar el borde ni NoData.
- **Validación:** comparar con la red IGAC 1:25 000 y con las subzonas IDEAM.

## 3.23 Volúmenes finitos
- **Exigencias:** esquema balanceado (*well-balanced*), positividad de h y tratamiento seco/mojado.
- **Verificación obligatoria:** reposo sobre fondo irregular, rotura de presa (solución de Ritter), transitorio sobre plano inclinado con onda cinemática analítica y conservación de masa.

## 3.24 CFL
Una condición necesaria para esquemas explícitos, no suficiente. Los términos de fricción rígidos con h → 0 requieren un tratamiento implícito o semi-implícito.

## 3.25 Conservación de masa
Debe cerrarse en cada paso y al final. Un error acumulado > 0,1 % en un modelo conservativo indica un defecto de implementación **[criterio propuesto para el proyecto]**.
