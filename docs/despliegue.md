# Despliegue

El contenedor sirve React compilado y todas las rutas FastAPI bajo un dominio. La aplicación necesita acceso a Internet en el navegador para el mapa base remoto. Los archivos oficiales incluidos y los cálculos en Python están dentro del contenedor. Las cargas se procesan en memoria, sin persistencia.

## Render

El [servicio público](https://hydropamplona-ai.onrender.com) usa un Blueprint de Render vinculado al [repositorio de GitHub](https://github.com/jefersonrincon05-lab/hydropamplona-ai). `render.yaml` configura un Web Service Docker gratuito, la rama `main`, el despliegue automático `checksPass` y la comprobación `/api/health`. Render inyecta `PORT`. El contenedor usa 3000 por defecto en local. En el plan gratuito, un servicio inactivo puede tardar en responder a la primera solicitud.

## Railway (migración prevista)

`railway.json` declara la compilación con el mismo `Dockerfile`, la comprobación `/api/health` y el reinicio ante fallos. Railway inyecta `PORT`, que el contenedor ya respeta, y entrega `RAILWAY_GIT_COMMIT_SHA` como argumento de compilación. El `Dockerfile` lo escribe en `build-info.json`, y `/api/version` lo informa junto con la fecha de compilación y la plataforma. En Render se usa `RENDER_GIT_COMMIT`. La creación del proyecto en Railway, la elección de plan y la vinculación del repositorio las hace el titular de la cuenta: el repositorio no contrata servicios. Mientras tanto, Render sigue siendo el despliegue público.

Verificación después de cada despliegue: `/api/version` debe mostrar el SHA de `main` y la plataforma esperada. La página **Ciudad 3D** debe cargar `/data/ciudad3d/manifest.json`.

## Integración y verificación de cambios aprobados

1. Actualizar las referencias remotas y revisar las ramas y PR aprobados desde la última versión. Crear una rama de integración desde `origin/main` y conservar los commits originales de cada agente. Resolver solapamientos en esa rama y comprobar con `git merge-base --is-ancestor` que contiene ambas contribuciones.
2. Ejecutar `python -m pytest -q`, `npm ci --prefix frontend` y `npm run build --prefix frontend`. Publicar la rama de integración y confirmar que GitHub Actions aprueba el commit candidato, incluida la comprobación de ambos terrenos en el contenedor con 512 MB.
3. Publicar en `main` mediante avance rápido o un merge que conserve ambos historiales. Si `main` avanzó durante la revisión, incorporar su nueva punta y volver a verificar el resultado antes de publicarlo.
4. En Render, comprobar que el repositorio de GitHub esté vinculado a `main` y que el despliegue automático espere a que pasen las comprobaciones. Confirmar que el evento está en estado `Live` y que su SHA coincide con el de `main`.
5. Verificar la página pública, `/api/health`, el terreno municipal y el de la cabecera, un cálculo hidrológico con valor de referencia y su exportación. Registrar el enlace público, el SHA de Render y la ejecución de GitHub Actions.

[Despliegues de Render](https://render.com/docs/deploys) · [Configuración del Blueprint](https://render.com/docs/blueprint-spec)

## Alternativas evaluadas

- Hugging Face Docker Spaces puede alojar el mismo contenedor con el puerto de la aplicación configurado en 7860 y modificaciones al README. Requiere una cuenta autorizada.
- Vercel puede alojar la compilación de Vite. En el diseño actual también se necesita un entorno Python con bibliotecas geoespaciales nativas, archivos de datos y límites de ejecución adecuados.
- Codex Sites ofrece alojamiento estático o un Worker JavaScript. El contenedor FastAPI con GDAL/PROJ necesita un servicio aparte.

Referencias: [Render Web Services](https://render.com/docs/web-services), [límites del plan gratuito](https://render.com/docs/free), [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker).

## Publicación desde un repositorio local

Desde la rama `main`, usando GitHub CLI con una cuenta que pueda crear repositorios y publicar flujos de Actions:

```sh
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git
gh repo create jefersonrincon05-lab/hydropamplona-ai --private --source=. --remote=origin --push
```

En Render, autoriza acceso al repositorio nuevo al crear el Blueprint. Los permisos de GitHub y Render se conceden en cada servicio. El Blueprint no requiere copiar tokens al código.
