# Estado del proyecto al iniciar la fase 1

Inspección del 4 de diciembre de 2026. El repositorio canónico es [jefersonrincon05-lab/hydropamplona-ai](https://github.com/jefersonrincon05-lab/hydropamplona-ai). GitHub confirmó escritura y la rama predeterminada `main`. El remoto local apuntaba al nombre anterior con punto terminal. La copia de trabajo usa ahora la URL canónica.

## Inventario inicial

| Elemento | Estado verificado |
| --- | --- |
| `main` | Base inicial `ddef556`. Incluía FastAPI, visor React/Leaflet, cartografía, estimación espacial de lluvia, racional y SCS-CN de evento, D8 y delimitación, exportaciones, modelos demostrativos y CI. |
| Claude | Rama `claude/nice-davinci-887wsr`. `16a0931` incorpora `libexpat1` al contenedor y una comprobación de terreno. `db2d306` añade `AGENTS.md`, auditoría, documentos científicos y pruebas independientes. |
| Antigravity | En las referencias y solicitudes de integración revisadas no había una rama o PR que permitiera atribuir cambios a Antigravity. Según la distribución de responsabilidades, el visor y su integración futura le corresponden. |
| Documentación | `README.md`, `docs/arquitectura.md`, `docs/metodologia.md`, `docs/fuentes.md` y `docs/despliegue.md` ya existían en `main`. La rama de Claude aportó `AGENTS.md`. No se localizó `CLAUDE.md` en esas referencias. |
| Producción | Render sirve la aplicación y respondió a la interfaz, la cartografía y los cálculos básicos. La prueba pública de terreno devolvió HTTP 500 en la revisión inicial. La corrección nativa pertenece a Claude y su publicación depende de integrar su cambio en la rama desplegada. |

## Entrega científica

La rama `dev-codex` conserva el historial de Claude hasta `db2d306` como base, sin duplicar sus documentos, pruebas ni arreglo nativo. Encima se incorpora la auditoría de particiones espaciales, la conversión de unidades, la comprobación independiente de masa y el exceso SCS-CN por intervalos y celdas. Las rutas de cálculo existente retienen el contrato de entrada compatible.

La integración de interfaz puede partir de [contratos_api.md](contratos_api.md). Las recomendaciones para Antigravity son consumir las banderas del racional y los diagnósticos geométricos, mantener visible la procedencia de la lluvia y etiquetar los incrementos SCS-CN como láminas por intervalo. Las líneas de investigación para Claude son justificar y contrastar CN–λ con datos locales, confirmar el protocolo de calibración independiente y evaluar el acondicionamiento D8 y las series de Pamplonita. [Auditoría original](ciencia/auditoria-2026-12.md) · [Protocolo de validación](validacion.md)
