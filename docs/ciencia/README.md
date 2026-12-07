# Base científica de HydroPamplona AI

Esta carpeta reúne la investigación técnica que sustenta la plataforma y el criterio con que se audita su desarrollo. Es documentación de referencia para personas y agentes (Antigravity, Codex, Claude). Las reglas obligatorias para agentes están resumidas en [`AGENTS.md`](../../AGENTS.md).

| N.º | Documento | Contenido |
| --- | --- | --- |
| 1 | [Marco teórico](01-marco-teorico.md) | Ciclo y balance hídrico, procesos, morfometría, IDF, hidrología urbana, hidráulica |
| 2 | [Ecuaciones y unidades](02-ecuaciones-y-unidades.md) | 25 métodos con variables, unidades SI y forma implementable |
| 3 | [Condiciones de aplicación](03-condiciones-de-aplicacion.md) | Hipótesis, rangos de validez y cuándo no usar cada método |
| 4 | [Algoritmos y pseudocódigo](04-algoritmos-y-pseudocodigo.md) | Procedimientos listos para implementar y verificar |
| 5 | [Fuentes geográficas de Pamplona](05-fuentes-geograficas-pamplona.md) | Datos verificados del territorio, fuentes oficiales y vacíos |
| 6 | [Viabilidad de la simulación urbana](06-viabilidad-simulacion-urbana.md) | DEM, motores existentes, costo numérico, alojamiento |
| 7 | [Arquitectura científica](07-arquitectura-cientifica.md) | Niveles de modelación, módulos, contratos y trazabilidad |
| 8 | [Casos de prueba](08-casos-de-prueba.md) | Resultados verificables a mano y su prueba automática |
| 9 | [Limitaciones e incertidumbre](09-limitaciones-e-incertidumbre.md) | Fuentes de error y cómo comunicarlas |
| 10 | [Prompts para Antigravity y Codex](10-prompts-agentes.md) | Instrucciones técnicas listas para usar |
| 11 | [Bibliografía](11-bibliografia.md) | Referencias con estado de verificación |
| 12 | [Evaluación de datos locales aportados](12-evaluacion-datos-locales.md) | Cartografía IGAC 1:1000 y 1:10 000, geodatabase del PBOT 2015 |
| 13 | [Acondicionamiento del DEM y terreno urbano](13-acondicionamiento-y-terreno-urbano.md) | Corrección de A-01, DTM de la cabecera, sensibilidad de la quema de cauces |
| 14 | [Gemelo urbano 3D](14-gemelo-urbano-3d.md) | Auditoría de la cartografía 1:1000, terreno urbano y regional, edificaciones con altura estimada, funciones del visor |
| 15 | [Datos y normativa](15-datos-y-normativa.md) | NASA POWER, estaciones IDEAM, comparación con Global Watershed, marco normativo y prioridades de datos |
| 16 | [Hidrograma de crecida](16-hidrograma-de-crecida.md) | Tc (Kirpich, Témez, California, NRCS), tormenta IDF por bloques alternos, HU NRCS y convolución, factor Cf |
| 17 | [Morfometría y red de drenaje](17-morfometria-y-red-de-drenaje.md) | Cuenca del río Pamplonita, red D8 con orden de Strahler, leyes de Horton, hipsometría, perfil del cauce y parámetros de forma |
| — | [Auditoría 2026-12](auditoria-2026-12.md) | Hallazgos sobre el código en `main` (commit `ddef556`) |

## Convenciones

- Unidades SI salvo que se indique. Lámina en mm, área en km², caudal en m³/s, volumen en m³, tiempo en h o min (siempre explícito).
- Identidades útiles: 1 mm sobre 1 km² = 1000 m³; 1 mm/h sobre 1 km² = 1/3,6 m³/s ≈ 0,27778 m³/s.
- Coordenadas de intercambio: WGS 84 (EPSG:4326). Cálculo métrico nacional: MAGNA-SIRGAS / Origen Nacional (EPSG:9377). Áreas de polígonos: proyección equivalente local.
- Una cifra del territorio solo se escribe si procede de un dato del repositorio, de una fuente citada o de un cálculo reproducible. Lo no confirmado se marca **[verificar]**.
- «Acumulación de flujo» (topografía) y «profundidad de inundación» (hidráulica) son magnitudes distintas y nunca se presentan como equivalentes.

## Estado de verificación de esta investigación

Fecha: 4 de diciembre de 2026. Los datos del territorio de los documentos 5 y 6 se calcularon con las capas incluidas en `data/`. Las referencias del documento 11 se clasifican como *verificada* (cita confirmada en una fuente primaria o índice editorial), *verificada parcialmente* (existencia confirmada, detalles por revisar) o *[verificar]*. Desde el entorno de esta investigación no fue posible descargar algunos documentos oficiales (POMCA, PBOT completo, tablas del RAS). Esos puntos se dejan como tareas explícitas, no como afirmaciones.
