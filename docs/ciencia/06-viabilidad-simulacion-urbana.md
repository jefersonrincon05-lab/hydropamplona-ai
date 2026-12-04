# 6. Viabilidad de la simulación urbana

## 6.1 Pregunta
¿Es viable una representación digital de Pamplona que simule cómo el agua baja de las laderas, atraviesa la ciudad, se concentra y llega a las quebradas y al río Pamplonita, con profundidades, velocidades y tiempos verificables?

**Respuesta corta:** sí, por niveles. Con los datos abiertos actuales (DSM de 30 m) es viable a escala de **cuenca y ladera**: cuencas, rutas de flujo, láminas, hidrogramas y tiempos de llegada aproximados. **No es viable a escala de calle**: profundidades en vías, efecto de bordillos y sumideros, o funcionamiento del alcantarillado. Eso exige un terreno de 1–2 m y el catastro de la red. Mostrar una «inundación urbana» calculada sobre el DSM de 30 m sería engañoso.

## 6.2 Qué permite cada terreno

| Terreno | Celda | Celdas en la cabecera (5,27 km²) | Representa | No representa |
| --- | --- | --- | --- | --- |
| Copernicus GLO-30 (DSM) | ~30 m | ≈ 5600 | Laderas, quebradas principales, cuencas aportantes | Calles (6–10 m de ancho), bordillos, canales, puentes |
| FABDEM | ~30 m | ≈ 5600 | Igual, sin el sesgo de edificios y vegetación | Igual |
| DTM fotogramétrico o LiDAR | 1–2 m | 1,3–5,3 millones | Calles, manzanas, canales a cielo abierto | Red enterrada (requiere SWMM) |

Una calle de 8 m queda dentro de una sola celda de 30 m junto con las fachadas vecinas. El DSM además asigna la altura de techos y copas. Por eso la red D8 urbana sobre GLO-30 no representa la escorrentía por las vías.

## 6.3 Evaluación de motores existentes

| Motor | Ecuaciones | Fortalezas | Limitaciones para este proyecto | Licencia y plataforma |
| --- | --- | --- | --- | --- |
| **Landlab OverlandFlow** (Adams et al., 2017) | Inercial local (de Almeida et al., 2012). Landlab incluye además componentes de onda cinemática | Python y NumPy, se integra con el backend, con documentación y pruebas | Inestable o imprecisa con Fr > 1 y pendientes fuertes (de Almeida y Bates, 2013); grilla regular; sin red de tuberías | MIT; Linux |
| **EPA SWMM 5.2** | Escorrentía por subcuencas (embalse no lineal), Horton, Green-Ampt o CN; tránsito 1D con onda dinámica en la red | Estándar de drenaje urbano; dual con superficie simplificada; `pyswmm` y `swmm-toolkit` en Python | No es un modelo 2D de superficie; requiere el catastro de la red | Dominio público; motor multiplataforma |
| **HEC-RAS 2D** (USACE) | Aguas someras completas o difusivas, volúmenes finitos sobre malla no estructurada con subgrilla | Referencia profesional; maneja régimen mixto; detalle de subgrilla sobre un DTM fino | Interfaz Windows; sin API web; ejecución por lotes en Linux **[verificar soporte en la versión 6.x]**; no apto como motor interactivo en Render | Gratuito (USACE) |
| **HEC-HMS** | Hidrología de eventos y continua: CN, Green-Ampt, HU, Muskingum, onda cinemática | Referencia para hidrogramas de cuenca | Agregado o semidistribuido; no da profundidades 2D | Gratuito (USACE); Java multiplataforma |
| **Iber** | Aguas someras 2D, volúmenes finitos, módulo de lluvia | Usado en Hispanoamérica; documentación en español | Interfaz de escritorio | Gratuito **[verificar condiciones]** |
| **ANUGA** | Aguas someras 2D, volúmenes finitos sobre triángulos | Python, código abierto | Requiere compilación; costo computacional | Apache 2.0 **[verificar]** |
| **LISFLOOD-FP** | Inercial local y aguas someras con subgrilla | Muy eficiente | Mismas limitaciones del esquema inercial en pendientes | Código abierto **[verificar licencia vigente]** |

**Recomendación:** no construir desde cero un solucionador 2D de producción. Se recomienda:

1. Implementar en el backend propio solo lo que es pequeño, verificable y necesario para la interactividad: acondicionamiento del DEM, generación distribuida de escorrentía, onda cinemática sobre la red D8 o MFD (nivel 2) e hidrogramas por convolución.
2. Usar Landlab para un prototipo 2D precalculado en sectores de pendiente moderada, verificando Froude y masa.
3. Usar HEC-RAS 2D (o Iber) fuera de línea como modelo de referencia para la cabecera cuando exista un DTM fino. Sus resultados se publican como capas precalculadas por escenario.
4. Usar SWMM cuando exista el catastro de la red. El acoplamiento 1D–2D es una fase posterior.

Un solucionador propio de volúmenes finitos se justifica solo con fines académicos y pasando la batería de verificación de [08 §8.4](08-casos-de-prueba.md).

## 6.4 Costo numérico y alojamiento

Estimación para aguas someras explícitas en la cabecera con celdas de 2 m: ≈ 1,3 millones de celdas. Con h = 0,3 m, u = 3 m/s y Cr = 0,7 → Δt ≈ 0,7·2/(3 + √(9,81·0,3)) ≈ 0,30 s. Un evento de 1 h requiere unos 12 000 pasos, es decir, ≈ 1,6·10¹⁰ actualizaciones de celda. Con NumPy vectorizado, a un rendimiento optimista de 10⁸ actualizaciones/s por núcleo, son del orden de 3 min por núcleo completo **[estimación de orden de magnitud]**.

El plan gratuito de Render ofrece 512 MB de RAM y una fracción de CPU, y suspende el servicio tras un periodo de inactividad. No es apto para simulaciones 2D bajo demanda. Opciones:

- **A:** precalcular escenarios (T, duración, humedad, impermeabilidad) fuera de línea y servir rásteres y series.
- **B:** un trabajador asíncrono de pago con cola de tareas.
- **C:** un modelo sustituto (IA) entrenado con las simulaciones físicas para la exploración interactiva, siempre etiquetado como aproximación del modelo físico.

## 6.5 Qué puede calcular la plataforma por nivel

| Resultado | Nivel 1 (actual, agregado) | Nivel 2 (distribuido, onda cinemática) | Nivel 3 (2D con DTM fino) |
| --- | --- | --- | --- |
| Lámina de escorrentía | Sí | Sí, por celda | Sí |
| Volumen escurrido | Sí | Sí | Sí |
| Caudal máximo | Racional y pico SCS de un bloque | Hidrograma en cualquier punto de la red | Sí |
| Hidrogramas | No (A-04) | Sí | Sí |
| Trayectorias de flujo | D8 topográfico | D8 o MFD con caudal | Vectores de velocidad |
| Profundidad del agua | No | En cauces, aproximada | Sí |
| Velocidades | No | Aproximada (Manning) | Sí |
| Tiempo de llegada | No | Sí | Sí |
| Extensión de inundación | No | No | Sí, con calibración |
| Balance de masa | Sí (láminas) | Sí | Sí |

## 6.6 Condición de veracidad
Ninguna capa de profundidad o extensión de inundación se publica sin: (1) un motor que resuelva la conservación de masa y cantidad de movimiento, (2) un terreno de resolución acorde, (3) el balance de masa reportado, y (4) una etiqueta de estado («no calibrado» o «calibrado con…»).
