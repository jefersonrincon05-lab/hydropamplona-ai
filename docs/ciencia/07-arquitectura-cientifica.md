# 7. Arquitectura científica recomendada

## 7.1 Principios
1. **Física primero:** toda salida numérica procede de una ecuación documentada en [02](02-ecuaciones-y-unidades.md) o de un modelo externo citado. La IA aproxima esos resultados; no los sustituye.
2. **Niveles explícitos:** cada resultado declara su nivel de modelación (1, 2 o 3) y lo que no representa.
3. **Trazabilidad:** cada ejecución guarda los parámetros, las fuentes y sus versiones, la semilla, la versión del código y el balance de masa.
4. **Unidades en la interfaz de programación:** los nombres llevan sufijo de unidad (`_mm`, `_km2`, `_m3_s`, `_min`), como ya hace el backend.
5. **Separación de magnitudes:** acumulación topográfica, lámina de escorrentía y profundidad hidráulica son tipos distintos en el contrato JSON y en la leyenda.

## 7.2 Niveles de modelación

```
Nivel 1 — Agregado (implementado)
  Precipitación areal (aritmético, Thiessen, isoyetas/IDW)
  Generación: racional (≤ 0,8 km²), SCS-CN
  Salidas: lámina, volumen, pico indicativo

Nivel 2 — Distribuido hidrológico (siguiente fase)
  DEM acondicionado (priority-flood/breaching) → D8 / MFD
  Parámetros por celda: CN o Green-Ampt desde WorldCover + grupos de suelo
  Lluvia distribuida: hietograma por celda (IDF + patrón espacial)
  Tránsito: onda cinemática en ladera y cauce, o tiempo-área
  Salidas: hidrogramas en puntos de la red, tiempo de llegada, láminas por celda, balance de masa

Nivel 3 — Hidráulico 2D (fuera de línea, por escenarios)
  Terreno: DTM ≤ 2 m en la cabecera; DSM/FABDEM en laderas
  Motor: HEC-RAS 2D / Iber / Landlab OverlandFlow (según tramo y Froude)
  Condiciones de borde: hidrogramas del nivel 2 en las quebradas
  Salidas: h, |V|, h·V, tiempo de llegada, extensión, balance de masa
  Publicación: rásteres precalculados (COG) por escenario

Capa IA (transversal)
  Sustitutos entrenados con resultados de los niveles 2 y 3, calibración (SCE-UA, bayesiana),
  interpolación de lluvia (KED/RF con covariables), clasificación de coberturas.
  Siempre con etiqueta "aproximación del modelo físico".
```

## 7.3 Módulos del backend propuestos

| Módulo | Responsabilidad | Estado |
| --- | --- | --- |
| `science.py` | Precipitación areal, racional y contrato agregado SCS-CN | Existe |
| `hydro_units.py` | Conversión de unidades y ponderación por área | Implementado en fase 1 |
| `scs_cn.py` | Exceso acumulado e incremental por celda o subárea | Implementado en fase 1, prescinde de tránsito |
| `terrain.py` | DEM, D8, pendientes, delimitación | Acondicionamiento implementado para los dos terrenos integrados. Quedan por implementar MFD y un tratamiento específico de mesetas |
| `scenario.py` | Comparación espacial de láminas | Existe |
| `tc.py` | Tiempo de concentración, varios métodos con rangos | Nuevo |
| `idf.py` | Curvas IDF (ajuste, ecuación, origen) e hietogramas | Nuevo |
| `infiltration.py` | Horton, Green-Ampt con balance | Nuevo |
| `hydrograph.py` | Hidrograma unitario SCS adimensional, convolución, Muskingum-Cunge | Nuevo |
| `routing.py` | Onda cinemática distribuida sobre la red (nivel 2) | Nuevo |
| `hydraulics/` | Adaptadores a Landlab, SWMM y lector de resultados HEC-RAS | Nuevo |
| `water_balance.py` | Contabilidad común de volúmenes y residuo | Implementado en fase 1 |
| `learning.py` | Bancos sintéticos y sustitutos | Existe |
| `provenance.py` | Metadatos de ejecución y fuentes | Nuevo |

## 7.4 Contrato de resultado (propuesta)

```json
{
  "model_level": 2,
  "method": "scs_cn_distributed+kinematic_wave_d8",
  "represents": ["lámina", "hidrograma", "tiempo de llegada"],
  "does_not_represent": ["profundidad urbana", "red de alcantarillado", "remanso"],
  "calibration": "no calibrado",
  "inputs": {"dem": "Copernicus GLO-30 2021 + priority-flood ε=1e-4", "rain": "...", "cn_table": "..."},
  "mass_balance": {"rain_m3": 0, "infiltration_m3": 0, "outflow_m3": 0, "storage_m3": 0, "relative_error": 0},
  "software_version": "git sha",
  "warnings": []
}
```

## 7.5 Flujo de verificación y validación
1. **Verificación (¿se resuelven bien las ecuaciones?):** casos analíticos de [08](08-casos-de-prueba.md) en el CI.
2. **Comparación entre modelos:** mismo evento en nivel 2 frente a HEC-HMS, y en nivel 3 frente a HEC-RAS 2D.
3. **Validación (¿representa la realidad?):** contra aforos, marcas de agua o registros de eventos. Hasta tenerla, toda salida dice «no validado con observaciones locales».
4. **Análisis de sensibilidad e incertidumbre:** Monte Carlo sobre CN, n, lluvia y Tc, con bandas en los hidrogramas.

## 7.6 Datos
- `data/` contiene capas abiertas pequeñas y documentadas en `docs/fuentes.md`.
- El DEM acondicionado del dominio por defecto se precalcula y se versiona junto con sus metadatos (método, ε, celdas modificadas).
- Los datos privados (catastro de la red, DTM municipal) van en `data/private/`, excluido del control de versiones.
