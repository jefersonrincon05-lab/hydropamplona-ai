# 5. Fuentes geográficas disponibles para Pamplona

## 5.1 Datos del territorio calculados con las capas del repositorio

Calculados el 4 de diciembre de 2026 con `data/` (procedencia en [`docs/fuentes.md`](../fuentes.md)). El DEM es Copernicus GLO-30 reproyectado a EPSG:9377, con celdas de 30,66 m. Las áreas de polígonos son geodésicas sobre el elipsoide WGS 84.

| Magnitud | Valor | Cálculo |
| --- | --- | --- |
| Área del municipio (polígono IGAC 54518) | ≈ 298 km² | Área geodésica |
| Área de la cabecera (zona censal urbana DANE 2018) | ≈ 5,27 km² | Área geodésica. No es el perímetro urbano del PBOT |
| Envolvente de la cabecera | 72,665–72,632° O; 7,352–7,390° N | Límites del polígono |
| Elevación del municipio (mín / mediana / máx) | 1515 / 2609 / 3806 m | DSM, EGM2008 |
| Percentiles de elevación 10/25/75/90 | 2115 / 2336 / 2866 / 3182 m | Curva hipsométrica |
| Integral hipsométrica del municipio | 0,483 | (z̄ − z_min)/(z_max − z_min) |
| Pendiente del municipio (media / mediana) | 25,2° / 25,7° | Diferencias centrales |
| Fracción del municipio con pendiente > 25° | 53,1 % | |
| Elevación de la cabecera (mín / mediana / máx) | 2207 / 2349 / 2741 m | DSM |
| Pendiente de la cabecera (media / mediana) | 14,1° / 12,1° | DSM, incluye edificaciones |
| Subzona 1601 Río Pamplonita (zona Catatumbo) | 124,4 km² del municipio; contiene toda la cabecera | IDEAM, zonificación hidrográfica |
| Subzona 1602 Río Zulia (zona Catatumbo) | 113,6 km² del municipio | IDEAM |
| Subzona 3701 Río Chitagá (zona Arauca, vertiente del Orinoco) | 60,2 km² del municipio | IDEAM |
| Depresiones interiores del DEM en el dominio | 1578 celdas sin acondicionar; 0 tras el relleno | Ver A-01 y [13](13-acondicionamiento-y-terreno-urbano.md) |

El municipio reparte sus aguas entre las vertientes del Catatumbo (Pamplonita y Zulia) y del Orinoco (Chitagá). La cabecera drena por completo a la subzona del río Pamplonita, así que **el dominio hidrológico de la ciudad es la cuenca alta del Pamplonita, no el polígono municipal**.

### Red de drenaje cercana a la cabecera

Cauces de la capa IGAC 1:25 000 incluida que intersecan la cabecera ampliada en ≈ 1 km: Río Pamplonita y las quebradas El Jarado, El Piñuelal, El Rosal, La Palma (Chorro Alcaparral), Los Cerezos, Los Negros ó El Escorial, Los Portillos, Monteadentro ó Carrongo, Navarro, San Antonio y Zipachá. Los nombres se transcriben como figuran en la capa (atributo `NOMBRE_GEOGRAFICO`).

### Estaciones IDEAM en el municipio (catálogo incluido)

| Código | Nombre | Categoría | Estado en el catálogo |
| --- | --- | --- | --- |
| 16010300 | PAMPLONA | Pluviométrica | Suspendida |
| 16015020 | ISER PAMPLONA | Climatológica principal | Activa |
| 16015120 | UNIVERSIDAD DE PAMPLONA - AUT | Agrometeorológica | En mantenimiento |

Para las series históricas se consulta DHIME, verificando intervalos, vacíos y la calidad de cada registro. Un estado «activa» en el catálogo no garantiza que existan series de intensidad (pluviógrafo) aptas para construir curvas IDF.

## 5.2 Catálogo de fuentes

Estado: **en repositorio** (capa incluida y documentada), **disponible** (fuente confirmada, falta incorporarla), **por confirmar** (existencia o contenido no verificados en esta investigación).

### Cartografía y terreno
| Fuente | Producto | Estado | Uso |
| --- | --- | --- | --- |
| IGAC | Límite municipal 54518 y drenaje sencillo 1:25 000 | En repositorio | Contexto, red de cauces, *stream burning* |
| DANE | MGN 2018, zona censal urbana | En repositorio | Cabecera (estadística) |
| Copernicus GLO-30 | DSM de 1″ (~30 m), EGM2008 | En repositorio | Cuencas, pendientes, D8 |
| NASA SRTMGL1 v003 | DSM de 1″, año 2000, EGM96 | Disponible | Contraste. Unificar el datum vertical |
| FABDEM (Hawker et al., 2022) | GLO-30 sin bosques ni edificios | Disponible, licencia no comercial **[verificar]** | Terreno más cercano a un DTM |
| ALOS AW3D30 (JAXA) | DSM de 1″ | Disponible **[verificar versión]** | Contraste |
| IGAC / Colombia en Mapas | Ortoimágenes, posibles DTM o LiDAR locales | Por confirmar para Pamplona | Escala urbana de 1–5 m |
| OpenStreetMap | Calles, edificios, cauces | Disponible (ODbL) | Geometría urbana, rugosidad, impermeabilidad |

### Cobertura, suelo e impermeabilidad
| Fuente | Producto | Estado | Uso |
| --- | --- | --- | --- |
| ESA WorldCover 2021 v200 | 10 m, 11 clases | En repositorio | C, CN y n por clase, con tabla justificada |
| IDEAM / SIAC | Corine Land Cover Colombia 1:100 000 | Disponible **[verificar periodo vigente]** | Cobertura oficial nacional |
| IGAC | Estudio general de suelos de Norte de Santander | Por confirmar | Grupo hidrológico de suelo |
| HYSOGs250m (Ross et al., 2018) | Grupos hidrológicos globales a 250 m | Disponible | Respaldo para CN. Baja resolución |
| GCN250 (Jaafar et al., 2019) | Número de curva global a 250 m | Disponible | Solo contraste, no adopción directa |
| Microsoft / Google Open Buildings | Huellas de edificios | Por confirmar cobertura en Pamplona | Fracción impermeable |

### Precipitación
| Fuente | Resolución | Estado | Uso |
| --- | --- | --- | --- |
| IDEAM, DHIME | Series puntuales | Disponible | Base obligatoria, con control de calidad |
| CHIRPS v2/v3 (Funk et al., 2015) | 0,05°, diaria, desde 1981 | Disponible | Climatología, patrón espacial, covariable de KED |
| NASA GPM IMERG V07 | 0,1°, 30 min, desde 2000 | Disponible (cuenta Earthdata) | Patrón temporal de eventos. Sesgos en montaña |
| Curvas IDF del IDEAM | Por estación | Por confirmar para 16015020 | Intensidad de diseño |
| Curvas sintéticas regionales (Vargas y Díaz-Granados, 1998) | Ecuación regional | Disponible en la literatura | Solo con advertencia: duraciones de 5–180 min, sesgos reportados |
| Estudio IDF «zona Los Alpes, Pamplona» | Local | Encontrado en búsqueda, cita completa **[verificar]** | Contraste local |

### Planificación, amenaza y estudios locales
| Fuente | Contenido | Estado |
| --- | --- | --- |
| PBOT de Pamplona, Acuerdo 010 de 2024 | Perímetro urbano, amenazas, suelos de protección | Enlace en `docs/fuentes.md`; contenido por revisar |
| Diagnóstico del PBOT (Alcaldía) | Antecedentes, amenazas | PDF publicado en el sitio de la Alcaldía; contenido por revisar |
| CORPONOR, POMCA del río Pamplonita | Diagnóstico, gestión del riesgo, en proceso de ajuste | Por obtener la versión vigente |
| CORPONOR, Resolución 0258 de 2020 | Reglamentación del uso del agua en la cuenca del Pamplonita | Citada en fuentes secundarias **[verificar]** |
| Minambiente, Plataforma Colaborativa 4 Río Pamplonita | Gestión de la cuenca | Disponible |
| UFPS, acotamiento de rondas de las quebradas Monteadentro, El Rosal y Navarro y del río Pamplonita en Pamplona | Rondas hídricas | Disponible (editorial UFPS) |
| Universidad de Pamplona (2007), modelación dinámica de caudales en la cuenca alta del río Pamplonita, balance de consumo | Balance hídrico | Referencia encontrada **[localizar en repositorio]** |
| UFPS, tesis: caudales máximos del río Pamplonita con modelos lluvia-escorrentía (2014) y SWAT 2000 en la cuenca media y alta (2006) | Antecedentes de modelación | Disponibles en el catálogo UFPS |
| Gobernación de Norte de Santander, informes de gestión del riesgo | Emergencias recientes | Disponibles |
| Prensa regional (Vanguardia, 10 de julio de 2026) | Emergencias por lluvias con Pamplona entre los municipios afectados | Referencia periodística, no técnica |
| Empresa de servicios públicos de Pamplona | Catastro de alcantarillado pluvial y combinado | **Solicitar.** Sin él no es posible modelar la red |

### Antecedentes de inundaciones y avenidas torrenciales

Esta investigación no encontró un inventario técnico consolidado de eventos para la cabecera. Hay reportes de emergencias por lluvias y crecientes en Pamplona (por ejemplo, julio de 2026) y estudios de rondas de las quebradas urbanas. Fuentes a consultar: inventario DesInventar, Unidad Nacional para la Gestión del Riesgo de Desastres (UNGRD), Consejo Municipal de Gestión del Riesgo, componente de amenazas del PBOT y POMCA. **Ningún evento histórico se incorpora a la plataforma sin una fuente primaria y una fecha.**

## 5.3 Vacíos críticos

> Actualización: la cartografía IGAC 1:1000 (curvas cada 1 m) y la geodatabase del PBOT 2015 cubren en parte los vacíos 1 y 2. Ver [12](12-evaluacion-datos-locales.md). El vacío 2 queda cubierto para la cabecera con `data/pamplona-dtm-cabecera-2m.tif` ([13](13-acondicionamiento-y-terreno-urbano.md)), con el datum vertical por confirmar.

1. Catastro del alcantarillado pluvial y de los sumideros.
2. Un modelo de terreno urbano de alta resolución (DTM ≤ 2 m).
3. Series de intensidad de lluvia de 5–60 min y curvas IDF locales verificadas.
4. Aforos o niveles en el río Pamplonita y en las quebradas, para calibración y validación.
5. Mapa de grupos hidrológicos de suelo a escala adecuada.
6. Inventario de eventos con fecha, lugar y magnitud.
