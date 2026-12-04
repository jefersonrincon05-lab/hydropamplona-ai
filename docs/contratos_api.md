# Contratos de API para integración

La API usa JSON UTF-8. OpenAPI se publica en `/openapi.json` y Swagger en `/docs`. Las rutas existentes conservan sus campos. Los nuevos diagnósticos y la relación de abstracción opcional son adiciones. Se responde HTTP 422 en entradas fuera de rango y errores de cálculo, con un campo `detail` de texto o de validación estructurada.

## POST /api/precipitation

- `basin` admite un Polygon, MultiPolygon o Feature válido, o un FeatureCollection de un solo polígono. Usar WGS 84 con coordenadas `[longitud, latitud]` en grados. La proyección LAEA local se indica en `area_projection`. Si se omite el límite, la respuesta marca `area_source: "municipal_reference"`. En otro caso indica `"provided_basin"`.
- `stations` admite entre 1 y 150 objetos con `id` único, `longitude`, `latitude` y `precipitation_mm` de un intervalo común. Las posiciones coincidentes y las láminas negativas o faltantes se rechazan.
- Los campos opcionales son `power` (0, 10] para IDW, `cell_size_m` y `band_width_mm` positivos. La malla admite hasta 16 000 celdas y la salida hasta 30 franjas.
- La respuesta incluye `area_km2`, `arithmetic_mm`, `thiessen_mm`, `isohyet_mm`, filas de áreas y capas GeoJSON `thiessen`, `isohyets` e `isohyet_lines` en WGS 84. `grid` informa paso efectivo y dimensiones.
- `partition_checks.thiessen` y `partition_checks.isohyets` incluyen `union_area_km2`, `area_sum_km2`, `symmetric_difference_km2`, `sum_minus_union_km2` y `tolerance_km2`. Una diferencia firmada negativa diminuta entre suma y unión proviene de redondeo.

## POST /api/runoff

El cálculo requiere `precipitation_mm`, `intensity_mm_h`, `area_km2`, `runoff_coefficient` [0, 1] y `curve_number` [30, 100]. Se pueden indicar `moisture` (`dry`, `normal`, `wet`), `initial_abstraction_ratio` [0, 1] por defecto 0,20, `duration_minutes`, `concentration_minutes` y los porcentajes y parámetros de cobertura existentes.

Las claves `rational` y `scs_cn` contienen `runoff_mm`, `losses_mm`, `volume_m3`, `peak_m3_s` y `water_balance`. `composition` indica los parámetros efectivos. `duration_at_least_tc` puede ser nulo si falta duración o Tc. `within_fhwa_recommended_area` comprueba el corte de 0,8 km² y `rational.warnings` explica las condiciones incumplidas o desconocidas. El pico numérico fuera del dominio sirve para comprobaciones de la ecuación. En SCS-CN se reportan la retención potencial, la abstracción teórica y efectiva y la retención posterior. El pico SCS es nulo sin ambas duraciones y, si está disponible, corresponde a un único bloque efectivo supuesto. La relación λ se propaga a `/api/scenarios/map` dentro de cada escenario.

## POST /api/hydrology/scs-cn/event

Una tormenta agregada, de hasta 2000 intervalos. Enviar las láminas **incrementales**, en orden cronológico. Mantener un evento por solicitud. El campo `area_km2` es positivo, el CN se suministra en condición normal de referencia y la humedad es opcional.

~~~json
{"rainfall_mm_by_interval":[10,5,20,25],"area_km2":1,"curve_number":75,"initial_abstraction_ratio":0.2}
~~~

La respuesta incluye series con la misma longitud en `cumulative_rainfall_mm`, `cumulative_runoff_mm`, `incremental_runoff_mm`, `incremental_losses_mm`, `incremental_runoff_m3` y `cumulative_runoff_m3`. `curve_number` conserva CN de entrada y ajustado, λ, S e Ia. `max_incremental_closure_error_mm` informa la diferencia entre acumular los incrementos y evaluar el exceso acumulado. `interval_balance` es un objeto con series y `total_balance` un objeto escalar. La duración de los intervalos no interviene en esta pérdida de evento. Para graficar, conservar las marcas de tiempo del archivo de entrada. Esta ruta entrega generación de escorrentía en la cuenca, sin hidrograma ni tránsito.

Para cálculo distribuido en Python, usar `scs_cn_event` con lluvia de forma `(tiempo, y, x)` o `(tiempo, subárea)` y área y CN compatibles con los ejes espaciales. Por ejemplo, `scs_cn_event([[50, 50]], [0.2, 0.8], [98, 70])` para dos subáreas. El llamador conserva CRS, eje temporal y máscara. El endpoint HTTP acepta un evento agregado. [Motor](../backend/scs_cn.py)

## POST /api/hydrology/balance

La entrada es un balance escalar en m³ con `precipitation_m3` y, opcionalmente, `inflow_m3`, `infiltration_m3`, `evaporation_m3`, `outflow_m3`, `initial_storage_m3`, `final_storage_m3` y `other_losses_m3`. Los términos ausentes tienen valor cero. El endpoint devuelve los términos, `storage_change_m3`, `residual_m3` firmado, `absolute_error_m3`, `relative_error` como fracción, `roundoff_tolerance_m3` y `within_tolerance`. Un balance suministrado que no cierre conserva HTTP 200 y marca `within_tolerance: false` para facilitar el diagnóstico.

~~~json
{"precipitation_m3":1000,"final_storage_m3":900}
~~~

Ese ejemplo devuelve +100 m³ de residuo y 0,1 de error relativo. La función Python admite matrices de términos compatibles por intervalo o celda. Los términos de pérdidas agregadas de racional y SCS-CN se contabilizan solamente en `other_losses_m3`. [Ecuaciones](ecuaciones.md) · [Límites científicos](limitaciones.md)
