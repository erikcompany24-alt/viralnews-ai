# ViralNews AI · Plataforma autónoma de YouTube Shorts de noticias

Rastrea noticias en tiempo real, detecta las que empiezan a hacerse virales, verifica que estén contrastadas, escribe el guion con IA,
narra, monta un vídeo vertical 1080×1920 con material con licencia, revisa la calidad, lo programa y lo publica en YouTube, y aprende de los resultados.

- Arquitectura completa: [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md)
- Claves necesarias, cómo conseguirlas, costes y alternativas gratis: [`docs/API_KEYS.md`](docs/API_KEYS.md)

## Gratis: Oracle Cloud + Gemini (recomendado si no quieres pagar nada)

Servidor gratuito de Oracle, IA gratuita de Gemini (con Groq de reserva), voz Edge TTS y bancos de imágenes gratis.
Guía sin terminal: [`docs/GRATIS.md`](docs/GRATIS.md) (usa `deploy/oracle-cloud-init.sh` y `docker-compose.free.yml`).

## De pago y más sencillo: Render en 10 minutos

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/erikcompany24-alt/viralnews-ai)

Un clic crea la app, la base de datos y Redis en Render. Abres la dirección que te da, creas tu cuenta y sigues los
«Primeros pasos» del panel (las claves se pegan en *Integraciones*, sin tocar archivos). Guía paso a paso: [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md).

## Alternativa: tu propio servidor con Docker

```bash
git clone <tu-repo> shorts && cd shorts
cp .env.example .env          # basta con POSTGRES_PASSWORD; las claves de API se pueden pegar luego en el panel
docker compose up -d --build
```

Abre `http://IP-DEL-SERVIDOR:3000`, crea tu cuenta y:
1. **Integraciones** → pega tus claves y conecta tu canal de YouTube.
2. **Configuración** → vídeos al día, horas, categorías, voz, estilos, modo (empieza por **Supervisado**). Sube música con licencia.
3. **Noticias** → «Rastrear ahora» y comprueba las fuentes (botón «Probar» en Configuración → Fuentes).
4. **Panel** → **ACTIVAR AUTOMATIZACIÓN**.

### HTTPS (necesario para OAuth de Google en producción)
Pon un proxy inverso delante del puerto 3000, por ejemplo Caddy:
```
shorts.tudominio.com {
    reverse_proxy localhost:3000
}
```
y en `.env`: `PUBLIC_BASE_URL=https://shorts.tudominio.com` y `API_BASE_URL=https://shorts.tudominio.com`.

### Escalar la producción
`docker compose up -d --scale render=3` monta 3 vídeos en paralelo (cada uno usa ~1–2 núcleos).

## Desarrollo local

```bash
# backend
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
uvicorn app.main:app --reload                                   # API en :8000
celery -A app.worker.celery_app worker -B -Q celery,render -c 2  # worker + planificador
# frontend
cd frontend && npm install && BACKEND_URL=http://localhost:8000 npm run dev   # panel en :3000
```
Requiere PostgreSQL, Redis y FFmpeg (con libass).

### Pruebas
```bash
cd backend && pytest -q
```
- `test_crawler_scoring.py`: rastreo real contra feeds servidos en local, deduplicación, agrupación, puntuación y huecos de calendario.
- `test_pipeline_e2e.py`: produce un Short completo (alineación de subtítulos, montaje FFmpeg, QC y programación). Sólo en el test se sustituyen Claude, la voz y los bancos de imágenes por dobles locales.

## Estructura
```
backend/app
  api/            endpoints REST del panel
  services/
    crawler/      conectores de fuentes + clustering
    scoring.py    puntuación viral
    selection.py  IA editorial (Claude)
    scriptwriter.py guiones + revisión
    tts/          voz con marcas de tiempo
    media/        bancos con licencia, imágenes IA
    render/       estilos, gráficos, subtítulos ASS, montaje FFmpeg
    qc.py         control de calidad
    youtube.py    OAuth, subida, cuota, estadísticas
    optimizer.py  aprendizaje a partir de resultados
    pipeline.py   orquestación de la producción
  worker/         Celery: ciclo de automatización y tareas
frontend/app      panel Next.js (Panel, Noticias, Vídeos, Calendario, Analítica, Configuración, Integraciones, Registros)
```

## Uso responsable
- Sólo material con licencia compatible (Pexels, Pixabay, Unsplash, Commons CC0/BY/BY-SA, imágenes IA o gráficos propios); nunca fotos de los artículos ni vídeos de otros creadores.
- Las recreaciones IA se rotulan en pantalla, se avisa en la descripción y se marca `containsSyntheticMedia` en YouTube.
- Cada vídeo enlaza sus fuentes originales en la descripción.
