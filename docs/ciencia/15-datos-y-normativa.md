# 15. Datos requeridos, fuentes evaluadas (NASA POWER, IDEAM, Global Watershed) y normativa

Este capítulo inventaría los datos que necesita el análisis de escorrentía urbana de Pamplona: qué hay hoy en el proyecto, qué aportan NASA POWER, el IDEAM y Global Watershed, y qué marco normativo colombiano rige cada producto. Las cifras de NASA POWER salen de `data/preparar_nasa_power.py` (consulta del 4 de diciembre de 2026). La comparación de cuencas sale de los puntos del capítulo 14.

## 15.1 Inventario de datos

| Dato | Uso | Fuente disponible | Estado | Brecha |
|---|---|---|---|---|
| Terreno urbano | Pendientes, direcciones de flujo, cuencas | DTM IGAC 1:1000, TIN de 2 m (cap. 13) | ✔ | Datum vertical no declarado; sin bordillos ni cunetas |
| Terreno regional | Cuencas aportantes de montaña | Copernicus GLO-30 (DSM) | ✔ | Incluye vegetación; 30 m |
| Edificaciones | Obstáculos, impermeabilidad | IGAC Constr_R | ✔ huellas | **Sin alturas** |
| Cobertura e impermeabilidad | CN, coeficiente C | IGAC 1:1000 + WorldCover 10 m | ✔ (supuestos) | Sin verificación en campo |
| Suelos (grupo hidrológico) | CN | — | ✘ | Estudio de suelos IGAC 1:100 000 o ensayos de infiltración; hoy se supone el grupo C |
| Precipitación de diseño (IDF) | Intensidad y período de retorno | IDEAM (curvas IDF por estación) | ✘ | Solicitar al IDEAM las curvas IDF de ISER Pamplona (16015020) o construirlas con sus series |
| Series de lluvia sub-diarias | Hietogramas, calibración | IDEAM DHIME (Universidad de Pamplona - AUT, 16015120) | ✘ | Descarga en DHIME; la consulta agregada en datos.gov.co no respondió en tiempo útil |
| Lluvia regional | Estacionalidad, balance | NASA POWER (MERRA-2) | ✔ resumen | No sirve para IDF (ver 15.2) |
| Niveles y caudales | Calibración y validación | IDEAM limnimétricas Curva Los Adioses (16017150), Acueducto Pamplona (16017140), Escuela Los Naranjos - AUT (16017200) | ✘ | Solicitar series y curvas de gasto |
| Alcantarillado pluvial y combinado | Capacidad de captación y conducción | Empresa de servicios públicos de Pamplona (EMPOPAMPLONA) | ✘ | Catastro de redes; IGAC Tuberi (0,5 km) no es un inventario |
| Cauces (sección y rugosidad) | Hidráulica 1D/2D | — | ✘ | Topobatimetría del Pamplonita y las quebradas |
| Eventos históricos | Validación | UNGRD, Consejo Municipal de Gestión del Riesgo, prensa | ✘ | Registro de inundaciones y avenidas con fecha y lugar |

## 15.2 NASA POWER

La consulta usa la API pública (sin clave) en el punto −72,6486, 7,3703, con la serie diaria 1981–2025 y la horaria 2001–2025. Los resultados están en `data/pamplona-nasa-power.json`.

- La celda MERRA-2 mide 0,5° × 0,625° (≈ 55 × 69 km) y tiene una **cota media de 1763 m**, frente a ≈ 2300 m en la cabecera.
- **Precipitación media anual: 1176 mm.** El régimen es bimodal: máximos en mayo (136 mm) y octubre (144 mm), y mínimos en enero (39 mm) y febrero (50 mm).
- Días por año con más de 10 mm: 27,5; con más de 20 mm: 5,9.
- Máximos anuales medios: 1 h 6,3 mm; 3 h 16,4 mm; 6 h 27,6 mm; 24 h 55,8 mm. La máxima diaria media es 45,7 mm y la mayor del período, 127 mm.
- Clima medio de la celda: 17,2 °C (más cálido que la cabecera por la diferencia de cota) y humedad relativa del 85 %.

**Conclusión.** El máximo horario medio de 6,3 mm muestra el suavizado del reanálisis: un aguacero convectivo de montaña supera con facilidad 30 mm/h. NASA POWER sirve para la estacionalidad, el balance hídrico regional y el contraste de órdenes de magnitud. **No sirve para curvas IDF ni para diseño de drenaje.** Por eso la simulación de Ciudad 3D deja la lluvia como parámetro y la rotula «ilustrativa».

## 15.3 IDEAM

El catálogo nacional de estaciones (datos.gov.co, `hp9r-jxuu`) lista 57 estaciones en la ventana −72,9 a −72,4 y 7,15 a 7,6. Para Pamplona importan:

| Código | Estación | Tipo | Estado | Interés |
|---|---|---|---|---|
| 16015020 | ISER Pamplona | Climatológica principal (desde 1972), 2340 m, en la cabecera | Activa | Serie larga: base para IDF y máximos diarios |
| 16015120 | Universidad de Pamplona - AUT | Agrometeorológica automática (desde 2004), 2362 m | En mantenimiento | Datos sub-horarios para hietogramas e intensidades cortas |
| 16010300 | Pamplona | Pluviométrica (1924–1964) | Suspendida | Registro histórico |
| 16017150 | Curva Los Adioses | Limnimétrica sobre el Pamplonita, en la ciudad (desde 2005) | Activa | Validación de caudales en la salida urbana |
| 16017140 | Acueducto Pamplona | Limnimétrica (desde 2005) | Activa | Cuenca alta |
| 16017200 | Escuela Los Naranjos - AUT | Limnigráfica automática aguas abajo | Activa | Hidrogramas de crecida |

Las series validadas se descargan en DHIME. Las curvas IDF se solicitan al IDEAM o se construyen con los máximos anuales por duración de 16015020 y 16015120. Ese ajuste de distribuciones corresponde al motor científico (Codex).

## 15.4 Global Watershed

Global Watershed (M. Heberger, mghydro.com) delimita cuencas sobre MERIT-Hydro (~90 m). Se consulta en `/api/terrain/catchment/global`. En la salida del río Pamplonita aguas abajo de la cabecera (−72,6380, 7,3757), los resultados fueron:

| Método | Área |
|---|---|
| D8 local sobre Copernicus 30 m acondicionado (ajuste de salida de 90 m) | **36,12 km²** |
| Global Watershed (MERIT-Hydro, alta precisión) | **36,39 km²** |
| D8 local sobre el DTM de 4 m | 5,79 km², truncada en el borde del DTM |

La diferencia entre los dos primeros es del 0,7 %, lo que valida la delimitación local a escala de cuenca. Para microcuencas urbanas (menos de unos 5 km²), la resolución de MERIT-Hydro no basta y manda el DTM de 4 m. Por eso el visor repite la delimitación sobre el DEM municipal cuando la cuenca toca el borde del DTM urbano.

Licencia: los datos derivados de MERIT-Hydro se distribuyen con CC BY-NC 4.0 u ODbL 1.0 según mghydro, y el servicio es experimental. Se usan como referencia, sin redistribuirlos.

## 15.5 Marco normativo

| Norma | Alcance para el proyecto |
|---|---|
| Ley 1523 de 2012 | Política nacional de gestión del riesgo de desastres: conocimiento del riesgo, responsabilidad municipal |
| Ley 388 de 1997 | Ordenamiento territorial: el POT/PBOT debe incorporar la gestión del riesgo |
| Decreto 1807 de 2014, compilado en el Decreto 1077 de 2015 (art. 2.2.2.1.3.1.1 y ss.) | Estudios básicos de amenaza por inundación y avenidas torrenciales para el POT: **escala 1:5000 en suelo urbano y de expansión**, 1:25 000 en rural; estudios detallados urbanos a 1:2000. La cartografía 1:1000 del IGAC cumple la escala; el DTM por TIN debe documentar su precisión vertical |
| Resolución 0330 de 2017 (RAS), modificada por la Resolución 0799 de 2021 | Diseño de alcantarillado pluvial. Período de retorno (art. 135): 3 años para tramos iniciales residenciales con área tributaria < 2 ha, 5 años para comerciales/industriales < 2 ha y para áreas de 2–10 ha, 10 años para > 10 ha [verificar en el texto oficial consolidado]. SUDS (art. 153): reducción del pico del hidrograma no menor del 30 % según la Resolución 0799 [verificar]. La lluvia de diseño sale de curvas IDF |
| Decreto 1076 de 2015 (sector ambiente) | Ordenación de cuencas (POMCA río Pamplonita, CORPONOR) y recurso hídrico |
| Decreto 2245 de 2017 y Resolución 957 de 2018 | Acotamiento de rondas hídricas: criterios de la guía técnica del MADS; la ronda del Pamplonita y las quebradas condiciona la ocupación |
| PBOT de Pamplona (Acuerdo 010 de 2024) | Zonificación de amenaza vigente en el municipio; los resultados del proyecto no la reemplazan |

**Implicación para la plataforma.** Los resultados actuales (D8, SCS-CN y tránsito por depósitos lineales) sirven para exploración y priorización. No constituyen el estudio básico ni el detallado exigido por el Decreto 1077 de 2015. Tampoco son un diseño según el RAS: faltan IDF del IDEAM, suelos, catastro de redes, hidráulica de cauces y calibración con las limnimétricas.

## 15.6 Prioridades de adquisición

1. Curvas IDF de ISER Pamplona (16015020), o sus máximos anuales por duración, solicitadas al IDEAM.
2. Series sub-horarias de 16015120 y niveles de 16017150 y 16017200 en DHIME, para calibrar el tránsito.
3. Catastro de alcantarillado de EMPOPAMPLONA.
4. Mapa de suelos y ensayos de infiltración para reemplazar el supuesto de grupo C.
5. Topobatimetría del Pamplonita y de las quebradas El Escorial y Monteadentro para un modelo hidráulico (motor de Codex).
