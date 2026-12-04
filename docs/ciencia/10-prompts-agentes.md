# 10. Prompts técnicos para Antigravity y Codex

Cada prompt asume que el agente leyó [`AGENTS.md`](../../AGENTS.md). Se copian tal cual y se ajusta solo lo que va entre `<>`.

## 10.1 Antigravity — Acondicionamiento del DEM (hallazgo A-01)

> Implementado en `backend/terrain.py` ([13](13-acondicionamiento-y-terreno-urbano.md)). El prompt se conserva como referencia para la siguiente mejora: resolver las mesetas con Barnes et al. (2014b).

```
Contexto: HydroPamplona AI. Lee AGENTS.md y docs/ciencia/auditoria-2026-12.md (A-01) y
docs/ciencia/04-algoritmos-y-pseudocodigo.md §4.1.
Tarea: en backend/terrain.py añade el acondicionamiento del DEM antes de _d8:
 1. Priority-flood con incremento ε (Barnes, Lehman y Mulla, 2014) sembrando el borde y las
    celdas contiguas a NoData. ε configurable, por defecto 1e-4 m.
 2. Devuelve en analyze_dem y delineate_catchment: celdas modificadas, relleno máximo (m) y método.
 3. Para el DEM por defecto, precalcula el resultado una vez (caché o archivo en data/ con metadatos).
 4. No cambies la API pública salvo para añadir campos.
Criterios de aceptación:
 - tests/test_verificacion_independiente.py::test_depresion_espuria_no_debe_truncar_la_cuenca
   pasa al retirar su marca xfail (retírala en el mismo commit).
 - Sobre data/pamplona-dem.tif: 0 depresiones interiores tras el relleno y área contribuyente
   máxima ≈ 351 km² (±2 %).
 - python -m pytest -q y npm run build --prefix frontend pasan.
 - Actualiza docs/metodologia.md (sección Terreno) con el método y su referencia.
```

## 10.2 Antigravity — Escorrentía por subáreas (A-03)

```
Tarea: en backend/app.py (surface_parameters) y backend/scenario.py, calcula SCS-CN por fracción
(impermeable, vegetal, resto) y pondera las láminas por área, en lugar de ponderar CN.
Mantén "effective_curve_number" solo como dato informativo, rotulado "CN equivalente".
El CN equivalente es el CN que, aplicado a P, reproduce la lámina ponderada; obtenlo con
inversión numérica y documenta que depende de P.
Aceptación: con 20 % CN 98 + 80 % CN 70 y P = 50 mm, la lámina es 13,50 mm (±0,01).
Ajusta test_cn_compuesto_subestima_la_escorrentia_de_subareas para reflejar el nuevo comportamiento.
El coeficiente C del método racional sigue ponderado linealmente.
```

## 10.3 Antigravity — Tiempo de concentración e IDF (A-05)

```
Tarea: crea backend/tc.py con Kirpich, Témez, California, Giandotti, retardo SCS y método de
velocidades TR-55 (docs/ciencia/02 §10). Cada función recibe unidades SI con sufijo, devuelve
minutos y declara su rango de origen. La API /api/tc devuelve todas las estimaciones, su mediana y
la dispersión, con advertencias si L, S o A salen del rango.
Crea backend/idf.py: ajuste Gumbel por duración, ecuación i = k·T^m/(d+c)^e, origen obligatorio
(IDEAM | ajuste local | sintética regional) y bloque alterno (§4.5).
No incluyas coeficientes IDF de Pamplona sin una fuente primaria verificada.
Aceptación: casos de docs/ciencia/08 §8.2 (Kirpich = 12,62 min para L = 1000 m y S = 0,05).
```

## 10.4 Antigravity — Hidrograma por convolución (A-04)

```
Tarea: backend/hydrograph.py con el hidrograma unitario adimensional SCS (tabla de NEH 630 cap. 16,
cita la tabla exacta usada), escalado con Tp = Δt/2 + 0,6·Tc y qp = 0,208·A/Tp, y convolución
del exceso incremental SCS-CN de un hietograma. Δt ≤ 0,133·Tc (verifica la cifra en NEH 630).
Devuelve la serie Q(t), Qp, tp y el volumen; comprueba Σ Q·Δt = 1000·A·Σ Pe.
La interfaz muestra el hidrograma y retira el "pico SCS de un bloque" o lo rotula como estimación rápida.
```

## 10.5 Antigravity — Nivel 2: onda cinemática distribuida

```
Tarea: backend/routing.py. Sobre el DEM acondicionado y la red D8, aplica a cada celda lluvia
→ exceso (SCS-CN incremental o Green-Ampt) → tránsito por onda cinemática (docs/ciencia/04 §4.8),
con n por clase WorldCover desde una tabla citada. Respeta CFL.
Salidas: hidrograma en un punto elegido, tiempo de llegada por celda y balance de masa (§4.12).
Rotula el resultado "nivel 2, sin red de alcantarillado, sin remanso".
Aceptación: plano inclinado (docs/ciencia/08 §8.2) y error de masa < 1e-6.
Presupuesto: < 30 s y < 400 MB en un dominio de 1,2 millones de celdas; si no se cumple, precalcula.
```

## 10.6 Codex — Revisión científica de un pull request

```
Rol: auditor científico de HydroPamplona AI. Lee AGENTS.md y docs/ciencia/.
Revisa el diff del PR <n> y reporta solo hallazgos verificables:
 1. Ecuaciones: compara cada fórmula con docs/ciencia/02 y su fuente; comprueba unidades y constantes.
 2. Dominio de validez: ¿se aplica un método fuera de docs/ciencia/03 sin advertencia?
 3. Conservación: ¿se reporta el balance de masa? ¿Hay recortes de h o umbrales que creen o destruyan masa?
 4. Etiquetado: ¿se presenta acumulación o lámina como inundación? ¿La IA sintética figura como predicción?
 5. Datos: ¿hay cifras del territorio, coeficientes o referencias sin fuente?
 6. Pruebas: ¿cada cambio numérico trae un caso calculado a mano?
Ejecuta python -m pytest -q y npm run build --prefix frontend, y adjunta la salida.
Formato: tabla ID | severidad | archivo:línea | hallazgo | evidencia | corrección propuesta.
```

## 10.7 Codex — Generar pruebas independientes

```
Escribe pruebas en tests/ para <módulo> usando valores calculados a mano o una implementación
de referencia separada (no importes la función bajo prueba para calcular el esperado).
Incluye: caso nominal, casos límite (P = 0, P = Ia, CN = 100, h → 0), invariantes
(conservación, monotonía, simetría) y consistencia de unidades (SI frente a inglés cuando aplique).
Documenta la deducción en un comentario y añade la fila a docs/ciencia/08-casos-de-prueba.md.
```

## 10.8 Codex — Verificación de un solucionador 2D

```
Ejecuta la batería de docs/ciencia/08 §8.4 sobre <motor/adaptador>. Reporta la norma L1 frente a
Ritter y Stoker, la velocidad máxima en el lago en reposo, el error de masa, el orden de convergencia
observado con 3 mallas y el número de Froude máximo. Falla si el error de masa es > 1e-6 o si la
velocidad del lago en reposo es > 1e-10 m/s.
```

## 10.9 Antigravity — Fuentes de datos

```
Antes de incorporar una capa o un coeficiente: (1) descarga desde la fuente primaria,
(2) documenta en docs/fuentes.md el producto, la versión, la fecha, el CRS, la licencia y la atribución,
(3) añade el procedimiento reproducible a data/preparar_capas.py,
(4) si un valor no se puede verificar, no lo inventes: deja el campo vacío y abre una tarea.
```
