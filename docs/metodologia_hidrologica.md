# Metodología hidrológica implementada

La primera fase calcula generación de escorrentía para un evento y verifica el balance de sus volúmenes. Esta guía describe el comportamiento del código. El [marco teórico](ciencia/01-marco-teorico.md) y la [auditoría de Claude](ciencia/auditoria-2026-12.md) conservan las referencias y la planificación de los módulos siguientes.

## Antes de calcular

1. Delimitar la cuenca de interés y registrar el punto de salida, el CRS y la procedencia. La máscara municipal integrada sirve para explorar el cálculo espacial. Una cuenca del Pamplonita requiere incluir sus laderas aportantes, incluso fuera del casco urbano.
2. Seleccionar registros del mismo evento y del mismo intervalo. Las láminas son incrementos en mm. Un intervalo sin registro es un faltante y debe identificarse antes de calcular.
3. Calcular la lluvia media con la [API de precipitación](contratos_api.md#post-apiprecipitation). Comparar mapa, campos de auditoría geométrica y sensibilidad al exponente IDW, a la malla y al ancho de franja.
4. Aplicar el racional para un pico indicativo con intensidad representativa de Tc en una cuenca pequeña. Usar SCS-CN para lámina y volumen de un evento con parámetros sustentados. Para una tormenta dividida en intervalos, enviar la secuencia del evento completa.
5. Conservar las entradas, su procedencia, el commit y el balance devuelto. Antes de reutilizar un resultado en diseño, revisar la [validación y sus límites](validacion.md).

## Cobertura y humedad antecedente

El endpoint agregado permite ponderar C y CN por fracción de área. El CN compuesto conserva la compatibilidad de la API. Para una cuenca heterogénea, el motor Python permite aplicar SCS-CN por celda o subárea y sumar los volúmenes. La no linealidad del método hace que estos dos cálculos puedan diferir. La humedad `dry`, `normal` o `wet` se aplica al CN de referencia mediante las relaciones empíricas de SWAT. Al cambiar la relación λ, se debe justificar o calibrar la combinación CN–λ. [HEC-HMS, pérdidas SCS-CN](https://www.hec.usace.army.mil/confluence/hmsdocs/hmstrm/canopy-surface-infiltration-and-runoff-volume/infiltration/scs-curve-number-loss-model) · [SWAT, §2:1.1](https://swat.tamu.edu/media/99192/swat2009-theory.pdf#page=126)

La lluvia de demostración es sintética. Las coordenadas de sus puntos proceden del catálogo. Para validar el modelo deben conseguirse series observadas independientes de precipitación y caudal. [Fuentes y licencias](fuentes.md) · [Limitaciones de esta fase](limitaciones.md)
