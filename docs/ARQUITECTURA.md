# Arquitectura · ViralNews AI (fábrica autónoma de YouTube Shorts)

## 1. Visión general

```mermaid
flowchart LR
  subgraph Fuentes
    GN[Google News RSS] --- RSS[RSS de medios]
    GD[GDELT] --- NA[NewsAPI]
    GT[Google Trends] --- RD[Reddit API] --- YT[YouTube tendencias] --- HN[Hacker News]
  end
  Fuentes --> CR[Rastreador<br/>dedup + clustering]
  CR --> SC[Puntuación viral]
  SC --> AI[IA editorial<br/>Claude]
  AI --> PIPE
  subgraph PIPE[Pipeline de producción · worker 'render']
    G[Guion + revisión] --> V[Voz TTS + marcas de tiempo] --> A[Recursos con licencia / IA / gráficos] --> R[Montaje FFmpeg 1080x1920] --> Q[Control de calidad + autocorrección]
  end
  Q -->|automático| CAL[Calendario]
  Q -->|supervisado/manual| REV[Revisión en el panel] --> CAL
  CAL --> UP[Subida YouTube Data API<br/>privado + publishAt]
  UP --> STATS[Estadísticas Data + Analytics API]
  STATS --> OPT[Optimizador] -->|pesos, ganchos, estilos| SC & G & A
  PANEL[Panel Next.js] <--> API[FastAPI]
  API <--> DB[(PostgreSQL)]
  API --> Q2[(Redis / Celery)]
```

| Servicio (docker-compose) | Tecnología | Función |
|---|---|---|
| `web` | Next.js 15 + Tailwind + Recharts | Panel oscuro responsive. Reenvía `/api/*` al backend (misma cookie, sin CORS). |
| `api` | FastAPI + SQLAlchemy 2 | API REST, login, OAuth de YouTube, ficheros de vídeo. |
| `beat` | Celery beat | Lanza `automation_tick` cada minuto. |
| `worker` | Celery (cola `celery`) | Rastreo, análisis IA, subidas, estadísticas, optimización. |
| `render` | Celery (cola `render`) | Producción de vídeos (CPU). Escalable: `--scale render=N`. |
| `db` | PostgreSQL 16 | Todo el estado. |
| `redis` | Redis 7 | Broker de tareas, bloqueos y latidos. |

Funciona 24/7 en un servidor cloud; no depende de ningún ordenador personal.

## 2. Ciclo automático (`app/worker/tasks.py::automation_tick`)

Cada minuto, si la automatización está activa:
1. **Rastreo** si toca (intervalo configurable, 15 min por defecto).
2. **Análisis IA** de noticias nuevas (cada 10 min, sólo noticias aún no analizadas).
3. **Planificación de producción** (modos automático y supervisado): calcula huecos libres en las próximas 36 h + reserva, resta lo que ya está en producción/listo, respeta un tope diario y lanza hasta 3 producciones por ciclo.
4. **Subidas**: vídeos `scheduled` cuya hora está a menos de `YOUTUBE_UPLOAD_LEAD_MINUTES` (por defecto 7 días, es decir, en cuanto se aprueban) se suben como **privados con `publishAt`**, así YouTube los publica a la hora exacta aunque el servidor esté ocupado. Si la cuota del día no alcanza, esperan.
5. **Estado de publicación** cada 15 min y **estadísticas** cada hora; **optimización** cada 6 h.

El botón **DETENER AUTOMATIZACIÓN** congela todo el ciclo (no se rastrea, produce ni sube). Las acciones manuales del panel siguen funcionando.

Modos: **Automático** (programa sin intervención), **Supervisado** (deja los vídeos en «pendiente de revisión»), **Manual** (sólo rastrea y analiza; tú pulsas «Crear vídeo» en la noticia).

## 3. Detección y puntuación de noticias

- `services/crawler/sources.py`: conectores. Las fuentes de **tendencia** (Trends, Reddit, YouTube, HN) son *señales*: suman interés pero **no cuentan como medio** para contrastar.
- `services/crawler/crawler.py`: dedup por URL; agrupación por similitud de titulares (Jaccard + coeficiente de solapamiento sobre tokens normalizados) en *stories*; cada rastreo guarda un *snapshot* (nº de fuentes y engagement) para medir **velocidad**.
- `services/scoring.py` (0–100):

| Componente | Peso | Cálculo |
|---|---|---|
| Velocidad | 0.22 | medios/engagement nuevos por hora en las últimas 2 h → detecta lo que *empieza* a crecer |
| Interés | 0.18 | nº de medios distintos + coincidencias con tendencias (+ juicio IA) |
| Actualidad | 0.17 | 1.0 si < 2 h, decae hasta la antigüedad máxima |
| Emoción | 0.15 | léxico + IA |
| Visual | 0.13 | IA (facilidad de ilustrar) |
| Viralidad social | 0.15 | engagement normalizado (upvotes/h, vistas/h) |

Multiplicado por categoría prioritaria (×1.15) y por el peso aprendido de la categoría (0.7–1.3).

- `services/selection.py`: Claude evalúa por lotes (actualidad, rumor, fiabilidad, interés, sensibilidad…) y **descarta** antiguas, rumores, poco fiables, sensibles o sin interés visual. **Contrastada** = ≥ `min_sources` medios distintos + no rumor + fiabilidad ≥ 6. Sólo las contrastadas, recomendadas y por encima de la puntuación mínima van a producción automática. Duplicados contra vídeos de los últimos 10 días se descartan.

## 4. Producción de un vídeo (`services/pipeline.py`)

1. **Guion** (`scriptwriter.py`): salida estructurada validada (Pydantic) con gancho → contexto → desarrollo → giro → cierre, rótulos, palabras a resaltar, visual por escena, título, descripción, hashtags, tono y música. Sólo hechos de las fuentes. Una **segunda llamada revisa** hechos, lengua y coherencia del título; si falla, se reescribe con el feedback. Incluye los aprendizajes del optimizador (mejores ganchos, duración).
2. **Voz** (`tts/engine.py`): ElevenLabs (alineación exacta por carácter), Edge TTS (marcas por palabra), OpenAI TTS o Piper (marcas estimadas y ancladas a silencios reales). Las palabras del guion se alinean con las de la voz (difflib) para que los subtítulos muestren el texto exacto aunque la voz lea «80.000» como «ochenta mil».
3. **Recursos** (`media/finder.py`): las escenas de más de 6,5 s se parten. Orden: Pexels/Pixabay (vídeo o foto alternando), Unsplash, Wikimedia Commons (sólo CC0/PD/CC BY/CC BY-SA) → imagen IA (etiquetada) → gráfico original generado. Nunca se usan fotos de los artículos ni vídeos de otros creadores. No se repite material usado en 30 días.
4. **Montaje** (`render/composer.py`): cada escena se convierte en clip 1080×1920 con movimiento de cámara (zoom in/out, paneos) o vídeo recortado; transiciones `xfade`; subtítulos ASS con palabra activa resaltada y palabras clave en color; titulares por escena; aviso «RECREACIÓN GENERADA CON IA»; créditos de fuente; barra de progreso; música con *ducking* bajo la voz; *whoosh* en transiciones (sintetizado, sin derechos de terceros); normalización a −14 LUFS; H.264 High + AAC, `+faststart`.
5. **Variedad**: `render/styles.py` combina 5 estilos base con variaciones aleatorias por vídeo (transiciones, movimientos, tamaño/posición de subtítulos, relleno *cover/blur*, gradación de color). El optimizador da más peso a los estilos que rinden mejor, con un 20 % de exploración.
6. **Control de calidad** (`services/qc.py`): resolución, códecs, duración (≤ 180 s), bitrate, pantallas negras (`blackdetect`), imagen congelada (`freezedetect`), silencios (`silencedetect`), sonoridad (`ebur128`), sincronía y cobertura de subtítulos, licencias de todos los recursos, etiquetado IA, revisión de hechos/lengua/título, noticia contrastada. **Autocorrección**: hasta 2 reintentos volviendo al paso necesario (guion, voz, recursos o montaje). Si no se arregla → «pendiente de revisión».

## 5. Publicación en YouTube (`services/youtube.py`)

- OAuth 2.0 web (`youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`); el *refresh token* se guarda **cifrado** (Fernet con `SECRET_KEY`).
- Subida reanudable en bloques de 8 MB con reintentos exponenciales; `containsSyntheticMedia=true` cuando hay recreaciones IA; categoría Noticias; idioma `es`.
- Descripción final: texto + **fuentes con enlace** + créditos de imágenes (autor/licencia) + aviso IA + atribución musical + hashtags.
- **Cuotas**: libro de cuota por día del Pacífico (como Google). Coste configurable por subida (`YOUTUBE_QUOTA_COST_INSERT`). Errores 5xx → reintento; cuota agotada → espera al reinicio; otros → «Error» visible en el panel.

## 6. Analítica y optimización (`services/optimizer.py`)

Vistas, me gusta y comentarios (Data API) + duración media, % visto medio, suscriptores ganados y `engagedViews` cuando la cuenta lo expone (Analytics API). Índice por vídeo = 60 % vistas relativas a la mediana + 40 % retención relativa. Desglose por temática, hora, duración, tipo de gancho, estilo visual y voz. Con ≥ 3 vídeos por grupo ajusta: pesos de categoría en la puntuación, pesos de estilo visual, ganchos de referencia y pistas para la IA guionista y editorial; sugiere mejores horas.

> El dato exacto de «siguen viendo vs. deslizan» de YouTube Studio **no está disponible por API**; se usa `engagedViews` + % visto como aproximación.

## 7. Seguridad y operación

- Todas las claves en variables de entorno; nada en el código. Panel protegido con contraseña → JWT en cookie `httpOnly`.
- Registros de actividad persistentes (pantalla «Registros») + logs estándar de cada contenedor.
- Latido del planificador y workers visibles en el panel; `restart: unless-stopped`; tareas con `acks_late` (si un worker muere, la tarea se reintenta).
- Escalado: más `render` para producir en paralelo; PostgreSQL y Redis gestionados si crece.

## 8. Modelo de datos (resumen)

`sources` → `news_items` → `stories` (cluster, puntuación, análisis IA) → `videos` (guion, voz, estilo, QC, programación, YouTube) → `assets` (licencia, autor, IA) · `video_stats` · `music_tracks` · `youtube_accounts` · `quota_usage` · `activity_logs` · `app_settings` (configuración + aprendizaje).
