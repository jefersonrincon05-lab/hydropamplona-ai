FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
COPY backend/ backend/
COPY data/ data/
COPY --from=frontend /build/dist frontend/dist
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --create-home hydro
USER hydro
EXPOSE 3000
CMD ["sh", "-c", "exec uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-3000}"]
