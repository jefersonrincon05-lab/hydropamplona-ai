# Decisiones técnicas de fase 1

| Decisión | Motivo y consecuencia |
| --- | --- |
| Rama científica sobre el trabajo compartido de Claude | Conserva su autoría, sus referencias, sus pruebas y la corrección de dependencias nativas. Los cambios propios del motor se pueden revisar respecto de `db2d306`. El visor queda bajo el flujo de Antigravity. |
| Separar unidades, balance y SCS-CN | Permite verificar cada ecuación sin acceder al servidor. `science.py` conserva la entrada de evento usada por FastAPI y mantiene el contrato de los clientes existentes. |
| Unidades explícitas y compatibilidad de la API | La conversión de mm y km² a m³ se centraliza. Se conservan las denominaciones históricas y se agregan diagnósticos y λ opcional. |
| Proyección adecuada a cada cálculo | GeoJSON usa WGS 84 para intercambio. Thiessen e isoyetas usan LAEA local para integrar superficies. El terreno geográfico integrado se reproyecta a EPSG:9377 para las distancias y áreas métricas del análisis ráster. |
| Exceso temporal SCS-CN evaluado sin restar acumulados cercanos | Las identidades algebraicas evitan pérdidas negativas de redondeo para incrementos muy pequeños. El balance registra el residuo y la discrepancia entre exceso acumulado e incremental. |
| CN compuesto y cálculo por celda disponibles | La API de evento agregado retiene la composición de área previa. El motor Python aplica CN propios de cada celda o subárea antes de sumar volúmenes. El resultado depende de la distribución y debe informarse. |
| Sin dependencias nuevas para el motor de fase 1 | Se reutilizan NumPy, Shapely, PyProj, Rasterio y FastAPI. Los módulos de infiltración, tránsito y simulación 2D deberán evaluarse por separado antes de añadir paquetes de gran tamaño. |

La interpolación IDW procesa bloques de 2048 nodos. La ruta temporal agrega una tormenta corta por solicitud. Los arreglos espaciales de lluvia y exceso tienen coste de memoria proporcional al producto de intervalos y celdas. Antes de exponer rejillas grandes se necesitan estimación de memoria previa, procesamiento por bloques o lotes y verificación con un tamaño representativo. [Arquitectura](arquitectura.md) · [Algoritmos](algoritmos.md)
