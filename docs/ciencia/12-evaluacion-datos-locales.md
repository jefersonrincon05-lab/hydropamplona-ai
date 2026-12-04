# 12. Evaluación de los datos locales aportados (diciembre de 2026)

El usuario aportó tres paquetes. Se extrajeron fuera del repositorio y se inventariaron con GDAL/Fiona. En `data/` solo se incorporaron productos derivados de la cartografía IGAC 1:1000 (DTM y drenaje de la cabecera, ver [13](13-acondicionamiento-y-terreno-urbano.md)). Del PBOT 2015 y de las capas prediales no se publicó nada (ver §12.5).

| Paquete | Formato | Contenido | Sistema de referencia |
| --- | --- | --- | --- |
| `Carto1000_54518000_20250429_shp.rar` | 51 shapefiles IGAC (modelo «CBasica V2.5»), 23 con entidades | Cartografía básica 1:1000 de la cabecera, 6,50 km² | MAGNA-SIRGAS 2018 / Origen Nacional (EPSG:9377) |
| `Carto10000_54518_20250111_shp.rar` | 25 shapefiles IGAC | Cartografía básica 1:10 000 del municipio, 297,5 km² | MAGNA-SIRGAS / Origen Nacional, sin código EPSG en el `.prj` |
| `2015_PBOT (Ajuste)` | File Geodatabase de ArcGIS, 43 capas, con archivos `.lock` residuales | Cartografía del ajuste del PBOT de 2015 | MAGNA-SIRGAS / Colombia Bogotá (EPSG:3116) |

Los XML de metadatos de IGAC solo registran el historial de geoprocesamiento (fechas de edición del 5 de julio de 2024 y el 20 de abril de 2026). No informan linaje, método de captura, fecha de las fotografías ni precisión. Esos datos se deben pedir al IGAC (Colombia en Mapas) **[verificar]**.

La ficha ICDE de la cartografía 1:1000 de Pamplona de 2025 documenta su licencia CC BY 4.0. El datum vertical de las cotas de la entrega sigue por confirmar con el IGAC. [Ficha ICDE](https://metadatos.icde.gov.co/geonetwork/srv/api/records/6429b9d8-1c8d-4861-a6ec-f2e5bb436195?language=all)

## 12.1 Lo más valioso

### A. Curvas de nivel 1:1000 a 1 m: permiten un DTM urbano de 2 m
- 3013 curvas entre 2181 y 2748 m, con intervalo de 1 m. La cota está en el atributo `CNAltura` y en la coordenada Z.
- Prototipo (TIN lineal sobre ≈ 1,1 millones de vértices, celda de 2 m): 1 625 510 celdas en la cobertura, calculadas en ≈ 40 s. El relieve muestra con claridad el valle del Pamplonita, el cauce y las terrazas. Pendiente mediana: 14,0°.
- Resuelve el vacío n.º 2 de [05 §5.3](05-fuentes-geograficas-pamplona.md) para la cabecera y hace viable el nivel 3 (hidráulica 2D) en la ciudad ([06](06-viabilidad-simulacion-urbana.md)).
- **Diferencia vertical con Copernicus.** Comparado a 30 m, DSM Copernicus − DTM 1:1000 da una mediana de +3,47 m (p5 = 0,54 m; p95 = 9,62 m). La diferencia casi no cambia entre celdas con edificios (+3,70 m) y sin ellos (+3,36 m). Eso sugiere, además del efecto de superficie, un **desfase sistemático de datum vertical**: Copernicus usa EGM2008, y el datum de las cotas IGAC no está declarado **[verificar con el IGAC: datum Buenaventura o modelo geoidal usado]**. No se combinan ambos terrenos sin resolverlo.
- Limitación: un TIN de curvas no representa bordillos ni cunetas (< 1 m), y produce aterrazamiento entre curvas. Puentes y coberturas de quebradas deben tratarse como estructuras.

### B. Edificaciones, zonas duras y vías 1:1000: fracción impermeable medida
- `Constr_R`: 4281 polígonos de construcción. La huella total es de ≈ 1,58 km², ≈ 24 % de la cobertura de 6,5 km².
- `ZDura`: 1417 polígonos (≈ 0,16 km²). `Via`: 2838 líneas (≈ 98 km). `Muro`: 6608 líneas (≈ 81 km). `Puente_L`: 245.
- Uso: calcular por celda las fracciones impermeables (techos y zonas duras) para el CN o el C por subárea (hallazgo A-03), y las obstrucciones (edificios como bloques o con porosidad) para el 2D.
- Los atributos de tipo son códigos de dominio IGAC (`CTipo`, `ZDTipo`, `VTipo`, `DEstado`…). **Sus significados deben tomarse del catálogo de objetos del IGAC**; no se deducen.

### C. Red de alcantarillado del PBOT (`Sistema_alcantarillado`)
- 4979 líneas en capas CAD: `COLECTORES` (2342; incluye los pozos dibujados como círculos), `TUBERIA6/8/10/12/16/20/24/30`, `TUB xx PVC`, `TUB 4 GRESS`, `BOXCULVER` (46, ≈ 3,3 km) y `CANALPIE`. Los nombres de capa sugieren diámetros en pulgadas **[verificar]**.
- 3 puntos de vertimiento (`Emisario Final`, `Villa Cristina`, `Río Chiquito`), compatibles con un sistema combinado que descarga al río **[verificar con la empresa de servicios]**.
- **Calidad geométrica limitada.** Del 84 km de colectores y tuberías de 8″, el 60,5 % cae dentro de manzanas y el 38,1 % dentro de edificaciones IGAC. No hay un desplazamiento sistemático que lo corrija, porque las manzanas del mismo PBOT coinciden con los edificios IGAC en un 89 %. Es un dibujo esquemático georreferenciado de forma aproximada.
- **Faltan** cotas de batea, pendientes, profundidades, materiales consistentes, sumideros y conectividad topológica. Sirve como inventario y esqueleto para SWMM, no como modelo hidráulico. Hay que pedir el catastro técnico a la empresa de servicios.

### D. Amenazas del PBOT: referencia de comparación
| Capa | Alta | Media | Baja |
| --- | --- | --- | --- |
| Inundación urbana (`Amenazas_Urbano_I`) | 0,59 km² | 3,42 km² | 9,98 km² |
| Avenida torrencial urbana (`_AT`) | 1,77 km² | 2,25 km² | 9,98 km² |
| Remoción en masa urbana (`_RM`) | 1,59 km² | 11,70 km² | 0,71 km² |
| Inundación rural | 5,54 km² | 114,15 km² | 174,62 km² |
| Avenida torrencial rural | 6,48 km² | 124,71 km² | 163,12 km² |
| Remoción en masa rural | 57,97 km² | 228,56 km² | 7,78 km² |

También hay `Zonificación_I/AT/RM` con «zonificación de amenaza» y «de riesgo». Uso: contrastar los resultados de la plataforma, por ejemplo las rutas de flujo y las zonas de acumulación, con la zonificación oficial. **No son verdad de terreno ni un resultado de la plataforma.** El estudio y el método que las sustentan deben consultarse en el documento técnico del PBOT. El ajuste es de 2015; el PBOT vigente es el Acuerdo 010 de 2024, así que hay que verificar si esta zonificación fue reemplazada.

### E. Coberturas y suelos
- `Coberturas_CLC_Nivel_3` (1127 polígonos, todo el municipio): pastos limpios 102,7 km², arbustal 58,5 km², herbazal 54,1 km², pastos enmalezados 38,5 km², bosque de galería 18,9 km², tejido urbano continuo 2,9 km², entre otras. Es metodología Corine nacional; sirve para la tabla CN/C/n junto con WorldCover y en contraste con ella.
- `Usos_del_suelo_actual` (2747 polígonos urbanos: residencial, comercial, equipamientos, lotes sin construir).
- `Geologia` (65 polígonos con códigos de unidad: pDo, Qc, K1tm, K1a, Jg, Qal… sin nombre ni descripción en la tabla) y `Geomorfologia` (14 unidades, entre ellas «Abanico fluviotorrencial», «Cono o lóbulo de flujo indiferenciado» y «Glacis de acumulación», evidencia geomorfológica de procesos torrenciales). Son insumo cualitativo para el grupo hidrológico de suelo; no lo reemplazan.

### F. Red hídrica, rondas y páramo
- IGAC 1:1000 `Drenaj_L`: 485 líneas (≈ 40 km), sin nombres. IGAC 1:10 000: 4908 líneas (≈ 1960 km) con algunos nombres. Las dos sirven para quemar cauces en el DEM (A-01) y validar la red derivada.
- PBOT `Red_Hídrica`: 286 líneas con códigos (por ejemplo `R-PAMPLONITA-K6-40`, `Q-MONTEADENTRO-K6401`, `Q-NAVARRO-K640-`). Su trazado se separa del drenaje IGAC 1:1000 una mediana de 73 m en la cabecera: es de escala menor.
- `Áreas_de_protección_hídrica` (rondas), `Áreas_de_páramo` y `Reservas_temporales_Rel_1150_2014`: contexto normativo.
- IGAC 1:10 000 `CNivel`: 1700 curvas de 1510 a 3800 m cada 10 m en todo el municipio. Es un DTM rural alternativo al DSM de 30 m, para el mismo control de datum.

## 12.2 Utilidad por componente de la plataforma

| Componente | Capa | Utilidad |
| --- | --- | --- |
| Terreno urbano (nivel 3) | IGAC 1:1000 `CNivel` | **Muy alta** |
| Acondicionamiento del DEM (A-01) | `Drenaj_L` 1:1000 y 1:10 000 | Alta |
| Escorrentía por subáreas (A-03) | `Constr_R`, `ZDura`, `Via`, CLC, usos | Alta |
| Red de drenaje urbano (SWMM) | `Sistema_alcantarillado`, vertimientos | Media: inventario sin cotas |
| Validación cualitativa | Amenazas I/AT/RM, geomorfología | Media-alta, como contraste |
| Terreno rural | IGAC 1:10 000 `CNivel` | Media |
| Contexto y planificación | Perímetro urbano (5,03 km²), clasificación del suelo, barrios, veredas, equipamientos | Media |
| Sin uso hidrológico | Predial rural, predios adquiridos por CORPONOR, infraestructura educativa, equipamientos de salud y socorro, ciclorrutas, piscinas | Baja o nula |

## 12.3 Coherencia entre fuentes (verificada)
- Municipio IGAC 1:10 000 frente al polígono IGAC del repositorio: IoU = 0,991; centroides a 8,9 m.
- Municipio PBOT frente a IGAC 1:10 000: IoU = 0,967; diferencia de Hausdorff de 1,35 km en algún tramo del límite.
- Perímetro urbano PBOT (5,03 km²) frente a la zona censal DANE (5,26 km²): IoU = 0,71. Son delimitaciones distintas, legal frente a estadística. La cobertura 1:1000 contiene el 93,4 % del perímetro PBOT.
- Manzanas PBOT frente a edificaciones IGAC 1:1000: el 89,1 % de la huella construida cae dentro de las manzanas, lo que indica buena georreferenciación del PBOT para esa capa.

## 12.4 Procedimiento recomendado para el DTM urbano
1. Unir las curvas 1:1000 con los puntos de cota y con las líneas de drenaje como líneas de quiebre.
2. Interpolar con un TIN restringido o con *topo to raster* (ANUDEM) en lugar del TIN libre, para reducir el aterrazamiento.
3. Generar celdas de 1 y 2 m en EPSG:9377 y documentar el datum vertical.
4. Fusionar con el DTM rural de las curvas 1:10 000, o con Copernicus/FABDEM corregido por el desfase vertical medido en la zona de traslape.
5. Acondicionar (A-01), con los puentes como aberturas.
6. Verificar con puntos de control y comparar con el drenaje IGAC.

## 12.5 Licencia, privacidad y publicación
- **IGAC.** La cartografía básica oficial suele distribuirse con licencia abierta y atribución **[verificar la licencia exacta del producto descargado]**. Hay que citar el producto, la escala, el código y la fecha.
- **PBOT 2015.** Es un insumo municipal de procedencia no documentada en el paquete. Antes de publicarlo en un repositorio público hay que confirmar la fuente oficial y el permiso.
- **Datos personales o prediales.** `Predial_Rural` incluye `Código_Predial` y `Dirección`, y `Predios_adquiridos_CORPONOR` datos de predios. **No se publican.** Si se usan, van a `data/private/` (excluido del control de versiones).
- **Tamaño.** Los shapefiles suman ≈ 460 MB y el DTM de 2 m ≈ 5 MB comprimido. Para el repositorio y el contenedor conviene publicar solo productos derivados y recortados (DTM, fracción impermeable por celda, red de drenaje simplificada), con el procedimiento de reproducción en `data/preparar_capas.py`.
