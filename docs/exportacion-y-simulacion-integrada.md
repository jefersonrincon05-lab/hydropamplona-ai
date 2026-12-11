# Simulación 3D integrada y exportación integral

Este documento describe la simulación de lluvia y escorrentía del visor Ciudad 3D, su escala cromática, la instantánea única del escenario y los archivos de exportación (Excel, PDF, JSON y ZIP).

## 1. Una sola simulación en Ciudad 3D

Las animaciones de lluvia, terreno y escorrentía se integraron en una sola simulación sobre la vista 3D de la cabecera. El modelo, la malla y el reloj son los mismos para todas las capas:

| Elemento | Fuente única |
|---|---|
| Terreno y red de drenaje | DTM IGAC de la cabecera remuestreado a 8 m, acondicionado y con flujo D8 (`backend/simulation.py`, `simulation_grid`) |
| CRS | MAGNA-SIRGAS / Origen-Nacional (EPSG:9377) con origen local del gemelo 3D |
| Evento | P, D y humedad antecedente del escenario principal de la plataforma (`input` en `main.tsx`) |
| Exceso de lluvia | SCS-CN por celda con el CN de su cobertura (servidor, `/api/simulacion/lluvia`) |
| Tránsito | Depósitos lineales en cascada sobre D8 con velocidades TR-55 (`frontend/src/rainsim.ts`; el mismo cálculo en numpy en `route_event`) |
| Reloj | `RunoffSim.time`: lo usan las celdas coloreadas, las partículas, las trayectorias, la lluvia y el panel de resultados |

P, D y la humedad son los mismos en Escorrentía, Ciudad 3D y en las exportaciones. Si se cambian en el panel del visor, cambia el escenario de toda la plataforma. La malla 3D usa un CN espacial por cobertura (suelo del grupo C), mientras que los métodos agregados (racional y SCS-CN del panel) usan el C y el CN compuestos del panel. El panel de resultados del visor muestra los dos valores para que no se confundan.

Cambiar la vista (Realista, Topográfico, Hidrológico), la perspectiva (2D o 3D) o la navegación (Aérea o Peatón) no reinicia el evento. Lo comprobó una prueba con Playwright: el evento seguía en t = 30 min después de pasar de Hidrológico 3D a Realista 2D.

Controles del visor:

- Iniciar, pausar, reanudar, reiniciar (vuelve al minuto 0 con los mismos parámetros) y quitar.
- Velocidad de ×30 a ×600 y barra de tiempo para saltar a cualquier minuto.
- Capas: celdas, trayectorias, partículas y lluvia.
- Transparencia, grosor de las trayectorias y modo de escala (automático o fijo).
- «Guardar captura para el informe»: guarda una imagen real del visor para la memoria PDF y el paquete ZIP.

Panel de resultados en tiempo real. Cada valor sale del estado del modelo:

- i, P acumulada, tiempo y duración;
- área simulada, CN medio de la malla, C del evento (Q/P), y C y CN del panel;
- Tc del escenario;
- lámina escurrida y pérdidas acumuladas, volumen;
- caudal instantáneo y caudal pico en la salida;
- balance (generado = salido + en tránsito);
- método y estado: lloviendo, vaciado de la red, en pausa o terminado.

## 2. Escala cromática

| | |
|---|---|
| Variable | Caudal de tránsito por celda (m³/s) del modelo conceptual de depósitos lineales |
| Colores | `#D5F3FF`, `#9ADCF5`, `#4DB7E5`, `#238CC7`, `#125A96`, `#062C54`, con interpolación continua entre ellos |
| Normalización | Logarítmica (log₁₀) entre el mínimo y el máximo |
| Mínimo | 10⁻⁴ m³/s. Por debajo, la celda no se colorea |
| Máximo automático | Caudal de equilibrio de la celda con mayor área contribuyente: (Q_máx/D)·A_máx. Es estable durante el evento y comparable en el tiempo |
| Máximo fijo | 10 m³/s, para comparar eventos distintos |
| Clases | Seis clases con límites logarítmicos equiespaciados: Muy baja, Baja, Moderada, Media, Alta, Muy alta |

La escala la calcula el servidor (`runoff_scale`, `/api/simulacion/escala`). El frontend la replica en `frontend/src/runoffScale.ts`. La misma escala colorea las celdas, las partículas y las trayectorias. La leyenda del visor muestra:

- el gradiente, el mínimo y el máximo;
- las clases con sus rangos;
- la unidad, la variable y la normalización;
- el valor bajo el cursor (caudal actual, caudal pico, clase y CN de la celda).

Los colores no representan profundidad, velocidad ni extensión de inundación. La red de alcantarillado no está modelada.

## 3. Instantánea única del escenario

`POST /api/exportacion/{xlsx|pdf|json|zip}` recibe el escenario completo de la interfaz (`SnapshotInput` en `backend/app.py`). Con esos datos, `backend/snapshot.py` recalcula en el servidor, con las mismas funciones de la API:

- escorrentía racional y SCS-CN;
- tormenta de diseño e hidrograma NRCS;
- Thiessen e isoyetas;
- escenarios;
- cuenca y morfometría;
- simulación 3D.

El identificador del escenario es `HP-` seguido de los 10 primeros caracteres hexadecimales del SHA-1 del escenario canónico. Todos los archivos de una exportación lo llevan, y no pueden contradecirse porque se generan de la misma instantánea. Un módulo que no se ejecutó queda marcado como «no ejecutado» con su motivo, y no se rellena con valores.

## 4. Libro de Excel (16 hojas)

`backend/workbook.py`. Hojas:

| Hoja | Contenido |
|---|---|
| 00 Resumen | Indicadores por método, módulos incluidos y advertencias |
| 01 Parámetros | Entradas con símbolo, unidad y campo de origen |
| 02 Coberturas | Ponderación de C y CN, con totales en fórmulas |
| 03 Resultados | Resultados racional y SCS-CN completos, con las ecuaciones |
| 04 Estaciones | Estaciones y registros |
| 05 Thiessen | Polígonos de Thiessen |
| 06 Isoyetas | Isoyetas |
| 07 Hidrograma | Serie temporal completa |
| 08 Crecida NRCS | Tormenta, curvas IDF e hidrograma unitario |
| 09 HU ordenadas | Ordenadas del hidrograma unitario |
| 10 Escenarios | Comparación de escenarios |
| 11 Cuenca y DEM | Morfometría, leyes de Horton, curva hipsométrica y perfil del cauce |
| 12 Validación | Comprobaciones y balance hídrico |
| 13 Trazabilidad | Versión, commit, fuentes y archivos del paquete |
| 14 Simulación 3D | Resumen, hidrograma de salida y supuestos |
| 15 Intensidad espacial | Distribución por clase y 200 celdas de mayor caudal |

Formato:

- Identidad `#173B4D`, `#137E92`, `#EAF4F7`, `#FFFFFF` y `#F2F5F7`.
- Banda de título, subtítulo y metadatos.
- Encabezados turquesa y filas alternadas.
- Paneles congelados, filtros y anchos según el contenido; el texto largo pasa a varias líneas.
- Formatos numéricos sin redondear el valor guardado.
- Impresión en A4 ajustada al ancho, con encabezado repetido y pie con número de página.

Los gráficos son editables en Excel:

- curva masa;
- hietograma más hidrograma (eje doble);
- hidrograma;
- racional frente a SCS-CN;
- escenarios;
- métodos de precipitación;
- coberturas;
- balance;
- curvas IDF;
- hidrograma unitario;
- hipsometría y perfil del cauce;
- hidrograma de la simulación y celdas por clase.

Los datos espaciales voluminosos van en archivos complementarios del ZIP: el CSV celda a celda y el GeoTIFF. La protección contra inyección de fórmulas se conserva: un texto del usuario que empieza por `=`, `+`, `-` o `@` se escribe precedido de `'`. Solo las fórmulas `=SUM(` que genera el propio programa quedan activas.

## 5. Memoria PDF (secciones 1–27)

`backend/memoria.py`. Secciones:

1. Portada
2. Información del proyecto y contenido
3. Resumen ejecutivo
4. Objetivo y alcance
5. Localización
6. Datos de entrada
7. Coberturas
8. Metodología
9. Estaciones
10. Thiessen
11. Isoyetas
12. Tormenta e IDF
13. Método racional
14. SCS-CN
15. Hidrograma unitario y crecida
16. Comparación de métodos
17. Escenarios
18. Cuenca y morfometría
19. Simulación 3D
20. Intensidad espacial
21. Balance hídrico
22. Validación
23. Análisis
24. Limitaciones
25. Conclusiones
26. Referencias
27. Anexos

Las ecuaciones se muestran con sustitución numérica. El documento lleva encabezado de identidad y «Página N de M». Las capturas del visor que se incluyen son reales, guardadas con el botón del visor.

Tablas corregidas:

- Antes: grupos fijos de 8 columnas, textos recortados a 120–300 caracteres y anchos fijos.
- Ahora:
  - anchos proporcionales al contenido (el mínimo es la palabra más larga);
  - texto completo en varias líneas y encabezado repetido en cada página;
  - página horizontal cuando la tabla no cabe en vertical;
  - si aun así no cabe, grupos de columnas que repiten la columna identificadora.
- La tabla PDF de `/api/export/pdf` (`exchange.py`) usa el mismo mecanismo.

## 6. Paquete ZIP

`backend/package.py`. Contenido:

- `metadata.json`: escenario, versión, commit, modo (completa o personalizada), estado de cada módulo, y ruta, tamaño y SHA-256 de cada archivo.
- `LEEME.txt`.
- `hydrolab-<id>.xlsx`, `.pdf` y `.json`.
- `tablas/`: resultados de la interfaz, hidrograma, escenarios e hidrograma de la simulación.
- `espacial/intensidad-escorrentia.csv`: cada celda activa con caudal pico, clase y coordenadas EPSG:9377.
- `espacial/caudal-pico.tif`: GeoTIFF float32 con EPSG:9377 y etiquetas de variable y unidad.
- `espacial/*.geojson` y `*.gpkg`: cuenca, red de cauces con orden de Strahler y capas de la interfaz.
- `imagenes/`: capturas del visor.

El modo personalizado (Resultados y exportación → Exportación integral → Personalizada) permite elegir los módulos y los archivos.

## 7. Rendimiento (antes y después)

Medido en el contenedor de desarrollo (Python 3.13, CPU compartida) con el evento P = 42 mm, D = 60 min, humedad normal: 4050 pasos de 2 s sobre 102 791 celdas activas.

| Operación | Antes | Después | Cambio |
|---|---|---|---|
| Tránsito numpy del evento (`route_event`), primera versión con bucle de interpolación por paso | ≈ 10 s | — | — |
| Con los incrementos de exceso precalculados (`np.interp` vectorizado) | — | ≈ 8 s | −20 % |
| Con índices compactos de celdas activas y `np.bincount` con `minlength` | — | 5,5–6,2 s | −40 % frente a la primera versión |
| Simulación en la exportación, segunda petición del mismo evento | 5,9 s | < 1 ms | `lru_cache` por (P, D, humedad, escala) |
| Exportación completa, primera petición (incluye la cuenca del Pamplonita y la simulación) | — | ≈ 10 s | — |
| Excel / PDF / ZIP con la instantánea ya en caché | — | 0,7 s / 0,6 s / 2,3 s | — |
| Estelas del visor (2400 trayectorias × 8 segmentos) | — | sin asignar memoria por cuadro | Los búferes de `LineSegmentsGeometry` se crean una vez y se actualizan en el sitio |

Los resultados numéricos no cambiaron con las optimizaciones: pico en la salida 30,023 m³/s a los 81 min y error de balance ≈ 10⁻¹⁴ %. Las pruebas `tests/test_exportacion.py` comprueban la conservación del volumen y la coincidencia con la tabla del servidor.

## 8. Limitaciones

- La simulación 3D es hidrológica y conceptual: depósitos lineales sobre D8 con difusión numérica. No calcula profundidades, velocidades de inundación, remanso ni desbordamiento.
- El hietograma de la simulación 3D es uniforme. La tormenta de bloques alternos del panel se aplica al hidrograma agregado, no a la malla.
- El grupo hidrológico de suelo C se asume en toda la malla.
- La red de alcantarillado disponible no es un inventario completo y no se modela.
- Las trayectorias y partículas avanzan aceleradas (hasta ×15) para que se vean. Su color sí es el caudal de la celda. Las gotas de lluvia son un efecto gráfico.
- WebGL no permite cambiar el grosor de las líneas básicas: las trayectorias usan `LineMaterial` (líneas gruesas) y las partículas cambian de tamaño.
- Una cuenca delimitada sobre un DEM cargado por el usuario no se reenvía al servidor: en la exportación sale como «no ejecutado».
- Las capturas del visor solo existen si el usuario pulsa «Guardar captura para el informe».

## 9. Pruebas y despliegue

```sh
python -m pytest -q
npm run build --prefix frontend
```

`tests/test_exportacion.py` cubre:

- conservación de volumen del port numpy;
- escala logarítmica estable;
- identificador común entre formatos;
- estructura y estilos del Excel (16 hojas, filtros, paneles, gráficos);
- protección contra inyección, ceros y textos largos sin recortar;
- módulos no ejecutados;
- secciones y paginación del PDF sin recortes;
- tabla PDF de 15 columnas;
- hashes de `metadata.json`;
- exportación personalizada.

El despliegue sigue igual: Railway construye el `Dockerfile` al fusionar en `main`, y `/api/version` informa el commit desplegado.


## Dominio de simulación: zona completa o cabecera

Ciudad 3D simula por defecto **toda la zona del gemelo** (recuadro regional de 18 × 18 km, 600 × 600 celdas de 30 m, 324 km²), no solo el casco urbano:

| Dominio | Terreno | Celda | Cobertura (CN) | Uso |
|---|---|---|---|---|
| `zona` (por defecto) | DSM Copernicus GLO-30 reproyectado a EPSG:9377, quema de cauces municipales (5 m) y relleno priority-flood | 30 m | ESA WorldCover (textura regional) sustituida por la cobertura IGAC donde hay casco urbano | Respuesta de las laderas y cauces que drenan hacia Pamplona |
| `cabecera` | DTM IGAC 4 m promediado a 8 m | 8 m | Cobertura IGAC urbana | Detalle del casco urbano |

- API: `GET /api/simulacion/{malla|lluvia|escala}?dominio=zona|cabecera`; el bloque de exportación acepta `simulation.domain`.
- El evento se prolonga hasta el percentil 99 del tiempo de viaje D8 (`drain_min`, unos 363 min en la zona), no 75 min fijos.
- El paso Δt máximo escala con la celda (5 s a 8 m, 7,5 s a 30 m, con f ≤ 1): el tránsito de la zona con P = 42 mm y D = 60 min tarda unos 17 s en el servidor (3386 pasos), con un error de balance menor que 1e-12 %.
- La red de drenaje del visor dibuja las celdas con área aportante ≥ 0,1 km² (zona) o ≥ 0,02 km² (cabecera), coloreadas con el caudal de tránsito del instante.
- El DSM incluye vegetación y edificios: es una aproximación del terreno, no un DTM. El modelo sigue siendo hidrológico conceptual: no da profundidades ni extensión de inundación.
