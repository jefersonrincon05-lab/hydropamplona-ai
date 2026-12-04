# Despliegue

El contenedor sirve React compilado y todas las rutas FastAPI bajo un dominio. La aplicación necesita acceso a Internet en el navegador para el mapa base remoto. Los archivos oficiales incluidos y los cálculos en Python están dentro del contenedor. Las cargas se procesan en memoria, sin persistencia.

## Render

Crear un Blueprint desde el repositorio y la rama `main`. El archivo `render.yaml` solicita un Web Service Docker gratuito y comprueba `/api/health`. Render inyecta `PORT`. Para el modo local, el contenedor usa el puerto 3000 por defecto. El plan gratuito puede suspender el servicio inactivo y las operaciones ráster o de entrenamiento pueden tardar durante el arranque. No requiere claves de mapas ni conexión a una base de datos. Confirmar cuota vigente antes de cambiar a un plan pago.

Para validar un despliegue, abrir la URL asignada, comprobar `/api/health`, abrir la delimitación, ejecutar una simulación y descargar un archivo.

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
