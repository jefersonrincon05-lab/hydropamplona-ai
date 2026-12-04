# Arquitectura

HydroPamplona AI usa React, TypeScript y Leaflet para los controles y la cartografía. Vite compila una aplicación estática que FastAPI sirve desde el mismo origen. NumPy, Shapely, PyProj y Rasterio procesan valores y geometrías en Python. Los resultados se muestran en la sesión del navegador y las API no guardan los archivos cargados.

El municipio y la cabecera son unidades administrativas. Una cuenca se suministra como un polígono GeoJSON de estudio. Se calcula el área en una proyección local equivalente y se conserva GeoJSON WGS 84 para interoperar con SIG.

Los módulos se incorporan en este orden:

1. Cartografía con fuentes trazables y capas intercambiables.
2. Precipitación espacial y métodos hidrológicos deterministas.
3. Controles de simulación, comparación y exportación.
4. Análisis topográfico y evaluación reproducible de modelos sobre datos sintéticos.

El diseño no requiere una base de datos para funcionar. Un servicio futuro de procesamiento asíncrono podría separar tareas ráster grandes de la API interactiva.
