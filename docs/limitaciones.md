# Límites científicos y operativos

| Tema | Qué permite esta fase | Condición antes de ampliar el uso |
| --- | --- | --- |
| Lluvia espacial | Comparar estimadores y auditar la cobertura geométrica | Más estaciones coetáneas, control de calidad, contraste con observaciones y sensibilidad espacial |
| Área de estudio | Usar una cuenca suministrada y distinguirla de la máscara municipal | Validar el punto de salida y la cobertura de todas las laderas aportantes |
| Racional | Estimar un pico bajo las hipótesis de una cuenca pequeña | Justificar C, duración, IDF e intensidad representativa de Tc. El volumen C·P es auxiliar |
| SCS-CN | Estimar exceso y pérdidas conceptuales, con λ configurable y CN espacial en Python | Sustentar humedad, grupos de suelo y parámetros CN–λ. La ponderación previa al cálculo puede sesgar el resultado |
| Hidrograma | Conservar el pico indicativo de un bloque efectivo en la API histórica | Obtener hietogramas con duración documentada, convolución normalizada y tránsito verificado |
| D8 | Obtener conectividad y acumulación topográfica tras rellenar depresiones y quemar cauces en los terrenos integrados | Contrastar límites y salidas con el POMCA y revisar las direcciones calculadas sobre las mesetas |
| Terreno urbano | Analizar las rutas de flujo locales con el DTM IGAC de 4 m de la cabecera | Confirmar el datum vertical con el IGAC y levantar cauces, bordillos, conexiones de drenaje y estructuras para modelar inundación urbana |
| Validación | Comprobar ecuaciones, balances y respuestas del software | Aforos y eventos independientes para estimar capacidad predictiva |

La primera fase carece de hidrodinámica, profundidades, velocidades y extensión de inundación. Horton, Green-Ampt, tránsito Muskingum e integración hidráulica quedan para etapas posteriores con sus propios casos de prueba. Desagregar espacialmente el exceso por CN ya es posible en el motor Python, pero la georreferenciación, el tránsito y las condiciones de frontera quedan bajo responsabilidad del modelo que lo integre. [Auditoría científica](ciencia/auditoria-2026-12.md) · [Viabilidad urbana](ciencia/06-viabilidad-simulacion-urbana.md)

La API limita la malla IDW a 16 000 celdas y 30 franjas, las estaciones a 150 y el evento agregado a 2000 intervalos. La verificación del contenedor se ejecuta con 512 MB. Estos límites describen los cálculos interactivos presentes. Las simulaciones ráster extensas necesitan un diseño por tareas, persistencia temporal y medición de recursos antes de habilitarse en Render.
