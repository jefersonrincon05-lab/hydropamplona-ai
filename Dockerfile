FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
# Railway y Render exponen el commit como argumento de compilación; GIT_COMMIT sirve en local.
ARG RAILWAY_GIT_COMMIT_SHA=""
ARG RENDER_GIT_COMMIT=""
ARG GIT_COMMIT=""
# Las ruedas de rasterio enlazan libexpat, que la imagen slim de Debian 13 ya no trae.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
COPY --chown=10001:10001 backend/ backend/
COPY --chown=10001:10001 data/ data/
COPY --chown=10001:10001 --from=frontend /build/dist frontend/dist
RUN commit="${RAILWAY_GIT_COMMIT_SHA:-${RENDER_GIT_COMMIT:-$GIT_COMMIT}}" \
    && printf '{"commit": "%s", "built_at": "%s"}\n' "$commit" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > build-info.json \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --create-home hydro
USER hydro
EXPOSE 3000
CMD ["sh", "-c", "exec uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-3000}"]
