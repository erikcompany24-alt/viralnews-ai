# Imagen única "todo en uno" para alojar la app en la nube (Render, Railway, Fly…):
# panel Next.js + API FastAPI + worker Celery + planificador en un solo servicio.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
ENV BACKEND_URL=http://127.0.0.1:8000 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FONT_DIR=/app/fonts MEDIA_DIR=/data/media SINGLE_ORIGIN=1 PORT=10000
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
WORKDIR /app
RUN mkdir -p /app/fonts && cd /app/fonts \
 && curl -fsSL -o Anton-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf \
 && curl -fsSL -o BebasNeue-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/bebasneue/BebasNeue-Regular.ttf \
 && curl -fsSL -o ArchivoBlack-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/archivoblack/ArchivoBlack-Regular.ttf \
 || echo "Aviso: fuentes no descargadas; se usará DejaVu Sans"
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt supervisor==4.3.0
COPY backend/ /app/
COPY --from=web /web/.next/standalone /web
COPY --from=web /web/.next/static /web/.next/static
COPY --from=web /web/public /web/public
COPY deploy/supervisord.conf /etc/supervisord.conf
COPY deploy/start.sh /start.sh
RUN chmod +x /start.sh && mkdir -p /data/media
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s CMD curl -fs http://127.0.0.1:${PORT}/api/health || exit 1
CMD ["/start.sh"]
