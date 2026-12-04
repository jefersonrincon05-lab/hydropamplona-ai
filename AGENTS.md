# AGENTS.md — Instrucciones permanentes para agentes

Este archivo aplica a todo agente que modifique este repositorio (Google Antigravity, OpenAI Codex, Claude u otros) y a las personas que lo revisan. La base científica completa está en [`docs/ciencia/`](docs/ciencia/README.md).

## Proyecto

HydroPamplona AI es una plataforma web científica para estudiar la escorrentía superficial en Pamplona, Norte de Santander, Colombia. El dominio hidrológico es la **cuenca alta del río Pamplonita y sus laderas aportantes**, no solo el casco urbano: la cabecera drena por completo a la subzona IDEAM 1601. No se vincula con otros proyectos.

Stack: FastAPI (Python 3.12, NumPy, SciPy, Shapely, PyProj, Rasterio), React + TypeScript + Vite + Leaflet, Docker en Render.

## Cómo trabajar

- Lee `README.md`, `docs/` y `docs/ciencia/auditoria-*.md` antes de cambiar código científico.
- Trabaja en una rama propia. No reescribas el historial ni sobrescribas el trabajo de otro agente; integra con merge.
- Los cambios del motor en `dev-codex` se documentan en [metodología](docs/metodologia_hidrologica.md), [contratos de API](docs/contratos_api.md) y [pruebas científicas](docs/pruebas_cientificas.md). Coordina cambios de interfaz y cartografía con Antigravity.
- Para publicar cambios aprobados de varios agentes, sigue la [integración y verificación del despliegue](docs/despliegue.md#integración-y-verificación-de-cambios-aprobados).
- Antes de proponer un cambio, ejecuta:
  ```sh
  python -m pytest -q
  npm run build --prefix frontend
  ```
- Si cambias el `Dockerfile` o las dependencias nativas, construye la imagen y consulta `/api/health` **y** `/api/terrain`.

## Reglas científicas (obligatorias)

1. **Nada inventado.** No escribas datos, coordenadas, coeficientes, curvas IDF, eventos históricos, resultados ni referencias sin fuente verificable. Si falta un dato, deja el campo vacío, márcalo **[verificar]** y documenta la tarea.
2. **Cada ecuación con su fuente, sus unidades y su dominio.** Verifica el [formulario general](docs/ciencia/02-ecuaciones-y-unidades.md) y documenta en [ecuaciones implementadas](docs/ecuaciones.md) las convenciones, referencias y tolerancias del código. Los nombres de variables y campos llevan sufijo de unidad (`_mm`, `_mm_h`, `_km2`, `_m3_s`, `_min`, `_m`).
3. **Dominio de validez.** Ningún método se aplica fuera de `docs/ciencia/03-condiciones-de-aplicacion.md` sin advertencia visible. Ejemplos:
   - Método racional solo con A < 0,8 km² y duración ≥ Tc.
   - Kirpich fuera de su rango de pendientes.
   - Aproximación inercial con Fr > 1.
4. **Topografía ≠ hidráulica.** La acumulación de flujo (D8, D∞, MFD) es un área contribuyente, no una inundación. La lámina de escorrentía no es una profundidad. Ninguna capa de profundidad, velocidad o extensión de inundación se publica sin un motor que resuelva masa y cantidad de movimiento, un terreno de resolución adecuada, el balance de masa y una etiqueta de calibración.
5. **Conservación de masa.** Todo modelo distribuido reporta lluvia, pérdidas, salida, almacenamiento y residuo relativo. Un residuo fuera de tolerancia se trata como error.
6. **DEM.** Copernicus GLO-30 es un modelo de **superficie** (DSM) de ~30 m. Sirve para cuencas y tendencias, no para calles, bordillos, canales ni alcantarillado. D8 y la delimitación usan siempre el DEM acondicionado (`backend/terrain.py`); no lo desactives por defecto. El DTM de la cabecera (IGAC 1:1000) tiene un datum vertical no declarado: **no lo mezcles con Copernicus** hasta resolverlo, y recuerda que solo cubre el casco urbano.
7. **IA subordinada a la física.** Los modelos entrenados con datos sintéticos se rotulan «aproximación del modelo físico, no validada con observaciones». Las métricas de emulación (MAE, RMSE, R²) no se presentan como capacidad predictiva. La calibración y validación con datos reales usan eventos independientes.
8. **Motores existentes primero.** Antes de escribir un solucionador hidráulico propio, evalúa Landlab, SWMM, HEC-HMS, HEC-RAS 2D o Iber (`docs/ciencia/06-viabilidad-simulacion-urbana.md`). Un solucionador propio debe pasar la batería de `docs/ciencia/08-casos-de-prueba.md` §8.4.
9. **Pruebas independientes.** Cada cambio numérico incluye un caso con el valor esperado calculado a mano o con una implementación de referencia separada, además de los casos límite y los invariantes. Registra el caso en `docs/ciencia/08-casos-de-prueba.md`. No desactives ni marques como `skip` una prueba para obtener verde. Las `xfail` estrictas documentan defectos conocidos y se retiran cuando el defecto se corrige.
10. **Normativa.** El RAS (Resolución 0330 de 2017, modificada por la 0799 de 2021) se cita solo con artículo y texto verificados en la fuente oficial. No codifiques períodos de retorno normativos sin esa verificación.
11. **Datos y licencias.** Toda capa nueva se documenta en `docs/fuentes.md` (producto, versión, fecha, CRS, licencia, atribución) y se reproduce desde `data/preparar_capas.py`. Los datos privados van en `data/private/`.
12. **Comunicación honesta.** La interfaz usa términos exactos («lámina estimada», «área contribuyente topográfica», «escenario ilustrativo, parámetros no calibrados») y no muestra más cifras significativas que las que sostiene la incertidumbre.

## Hallazgos abiertos de la auditoría

Ver `docs/ciencia/auditoria-2026-12.md`. Prioridad:

| ID | Hallazgo |
| --- | --- |
| A-01 | ~~Acondicionar el DEM antes de D8~~ Corregido; pendiente resolver mesetas sin ε (ver `docs/ciencia/13-…`) |
| A-03 | Escorrentía SCS-CN por subáreas en lugar de CN ponderado |
| A-04 | Hidrograma por convolución en lugar del pico de un solo bloque |
| A-05 | Módulos de Tc e IDF con origen documentado |
| A-06 | Ampliar la red de estaciones y usar covariables para la lluvia |

Los prompts de implementación están en `docs/ciencia/10-prompts-agentes.md`.
