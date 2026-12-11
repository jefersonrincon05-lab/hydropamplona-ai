# HydroPamplona AI

Plataforma web en español para explorar precipitación, escorrentía superficial y terreno de Pamplona, Norte de Santander. Incluye una demostración de lluvia sintética y admite insumos del usuario.

## Instalación y ejecución

Requisitos locales: Python 3.12 y Node.js 22.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
uvicorn backend.app:app --host 0.0.0.0 --port 3000
```

Abrir [http://localhost:3000](http://localhost:3000). FastAPI publica los contratos en `/docs`. Para editar la interfaz con recarga, mantener FastAPI en 3000 y ejecutar `npm run dev --prefix frontend`. Vite envía `/api` y `/data` al backend.

## Uso

1. Explorar las capas disponibles en el mapa. En Territorio, seleccionar una salida para delimitar el área contribuyente con el DEM. En Precipitación también se puede cargar un polígono o multipolígono GeoJSON WGS 84.
2. Cargar un CSV UTF-8 o un Excel XLSX. La primera fila requiere `id,longitud,latitud,precipitacion_mm`. La tabla puede incluir `fecha` en ISO 8601 sin zona horaria, con el mismo intervalo de acumulación en todas las estaciones comparadas. La interfaz abre el intervalo más reciente y permite escoger otro para recalcular. Usar un punto como separador decimal en CSV delimitado por coma.
3. O usar la lluvia observada: Precipitación carga automáticamente un evento real de las estaciones automáticas del IDEAM (registros de 10 min, datos.gov.co `s54a-sgyg`) y permite elegir entre los 20 días de mayor lluvia en la estación Universidad de Pamplona. Comparar precipitación aritmética, Thiessen e isoyetas. Revisar las franjas, pesos y áreas.
4. Alterar los parámetros del simulador y comparar escenarios. Con una cuenca activa, seleccionar una alternativa para mapear la diferencia de lámina respecto de los parámetros activos. Los campos hidrológicos precargados sirven para explorar el método.
5. Consultar el análisis topográfico disponible o subir un GeoTIFF de elevación con CRS declarado y valores en metros. Exportar los resultados desde la interfaz: la exportación integral genera un libro de Excel de 16 hojas, la memoria de cálculo en PDF y un paquete ZIP con metadatos, todos del mismo escenario.

El territorio administrativo sirve como contexto. La estimación de caudales para una cuenca real requiere delimitarla y caracterizarla con insumos verificados. La herramienta no es una modelación hidráulica validada.

## Desarrollo y documentación

```sh
python -m pytest -q
npm run build --prefix frontend
```

- [Ejemplo integral con la lluvia real del 18 de septiembre de 2019](docs/ejemplos/integral/README.md)
- [Lluvia observada del IDEAM: descarga, control de calidad e IDF indicativa](docs/datos-ideam.md)
- [Contexto hidrológico y geológico de Pamplona (introducción)](docs/contexto-pamplona.md)
- [Interfaz: ingreso de datos y salidas](docs/interfaz-entradas-salidas.md)
- [Arquitectura](docs/arquitectura.md)
- [Métodos y referencias](docs/metodologia.md)
- [Fuentes y atribuciones](docs/fuentes.md)
- [Despliegue y alojamiento](docs/despliegue.md)
- [Base científica y auditoría](docs/ciencia/README.md)
- [Motor de fase 1, balance y exceso por intervalos](docs/metodologia_hidrologica.md)
- [Contratos de API y pruebas científicas](docs/contratos_api.md)
- [Simulación 3D integrada y exportación integral (Excel, PDF, ZIP)](docs/exportacion-y-simulacion-integrada.md)
- [Instrucciones para agentes](AGENTS.md)
