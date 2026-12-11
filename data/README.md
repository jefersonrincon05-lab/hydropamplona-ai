# Datos abiertos

Consulta [fuentes](../docs/fuentes.md) para conocer la procedencia y condiciones de las capas distribuidas. Los archivos de usuarios se procesan en memoria. Mantén los archivos privados de trabajo en `data/private/`.

## Lluvia observada IDEAM (`ideam/`)

Registros de precipitación de 10 min y 5 min de siete estaciones automáticas del IDEAM (datos.gov.co, conjunto `s54a-sgyg`, CC BY-SA 4.0).

- `<codigo>-lluvia.csv`: solo registros con lluvia.
- `cobertura.json`: registros por año.
- `resumen.json`: control de calidad, climatología, IDF indicativa y eventos.

Se regeneran con `scripts/descargar_ideam.py` y `scripts/procesar_ideam.py`. Detalle en [docs/datos-ideam.md](../docs/datos-ideam.md).
