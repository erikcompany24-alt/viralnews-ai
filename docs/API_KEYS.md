# Guía de claves y servicios externos

Precios orientativos a diciembre de 2026: **compruébalos siempre en la web del proveedor**, cambian a menudo.
**Todas las claves se pegan en el panel, en *Integraciones*** (también pueden ponerse como variables de entorno). Todo lo que no configures aparece en el panel como **«Pendiente de configuración»** y el sistema no inventa resultados.

## Resumen

| Servicio | Variable(s) | ¿Imprescindible? | Coste | Alternativa gratuita |
|---|---|---|---|---|
| **Google Gemini** | `GEMINI_API_KEY` | **Sí, una de las tres IA** | **Gratis** (con límites diarios) | — |
| Groq | `GROQ_API_KEY` | No (reserva automática) | Gratis (con límites) | — |
| Claude (Anthropic) | `ANTHROPIC_API_KEY` | No (mejor calidad) | De pago por uso | Gemini / Groq |
| YouTube OAuth | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` | **Sí** (publicar) | Gratis | — |
| YouTube API key | `YOUTUBE_API_KEY` | No (tendencias) | Gratis | — |
| Voz ElevenLabs | `ELEVENLABS_API_KEY` | No | Suscripción | Edge TTS / Piper |
| Voz e imágenes OpenAI | `OPENAI_API_KEY` | No | Pago por uso | Edge TTS / gráficos generados |
| Pexels | `PEXELS_API_KEY` | Muy recomendable | Gratis | — |
| Pixabay | `PIXABAY_API_KEY` | Recomendable | Gratis | — |
| Unsplash | `UNSPLASH_ACCESS_KEY` | Opcional | Gratis | — |
| Reddit | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Opcional | Gratis (uso no comercial y moderado) | Google Trends + GDELT |
| NewsAPI | `NEWSAPI_KEY` | Opcional | Plan gratuito sólo para desarrollo | GDELT + Google News (ya incluidos) |
| S3 / R2 | `S3_*` | Opcional | R2: 10 GB gratis | Disco del servidor |

Sin clave y ya activos: Google News RSS, RSS de medios, Google Trends RSS, GDELT, Hacker News, Wikimedia Commons, Edge TTS.

---

## 1. IA de texto

**Gratis — Google Gemini** (`GEMINI_API_KEY`): entra en https://aistudio.google.com/app/apikey con tu cuenta de Google → *Create API key* → pégala en *Integraciones*. El plan gratuito tiene límites de peticiones por minuto y día (de sobra para unos pocos vídeos diarios) y Google puede usar lo enviado para mejorar sus productos. Modelo por defecto `gemini-flash-latest` (cámbialo en el panel si Google lo renombra).

**Gratis — Groq** (`GROQ_API_KEY`), de reserva: https://console.groq.com/keys. Si Gemini da error de límite, la app usa Groq automáticamente.

### Claude (opcional, de pago) · `ANTHROPIC_API_KEY`
1. Entra en https://console.anthropic.com → *Settings → API Keys* → **Create Key**.
2. Añade método de pago y un límite de gasto mensual (*Limits*).
3. Pégala en el panel: *Integraciones → Inteligencia artificial*.

Uso: analizar lotes de noticias, escribir y revisar guiones. Modelo por defecto `claude-opus-5-5` (≈ 4 $ / 20 $ por millón de tokens de entrada/salida).
**Coste estimado**: ≈ 0,10–0,20 $ por vídeo (guion + revisión) y ≈ 1–2 $/día de cribado con Opus. Con `LLM_MODEL_FAST=claude-haiku-5-5` el cribado cuesta céntimos al día.

## 2. YouTube · OAuth 2.0 (imprescindible para publicar)
1. https://console.cloud.google.com → crea un proyecto.
2. *APIs y servicios → Biblioteca*: habilita **YouTube Data API v3** y **YouTube Analytics API**.
3. *Pantalla de consentimiento OAuth*: tipo **Externo**, añade tu email como **usuario de prueba**. Ámbitos: `youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`.
4. *Credenciales → Crear credenciales → ID de cliente OAuth → Aplicación web*. En **URI de redirección autorizados** pon exactamente:
   `https://TU-DOMINIO/api/youtube/oauth/callback` (el panel te muestra la URI exacta en *Integraciones*).
5. Pega *Client ID* y *Client secret* en *Integraciones → Canal de YouTube* y pulsa **Conectar mi canal**.

**Importante (requisitos de Google):**
- **Auditoría**: los proyectos de API no verificados sólo pueden subir vídeos **privados**. Para publicar en público automáticamente debes solicitar la auditoría de cumplimiento de la YouTube API (formulario *YouTube API Services – Audit and Quota Extension*). Mientras tanto, los vídeos quedarán privados y podrás hacerlos públicos desde YouTube Studio.
- **Modo de prueba**: con la pantalla de consentimiento en «Prueba», el *refresh token* caduca a los 7 días; publica la app (estado «En producción») para que no caduque.
- **Cuota**: 10.000 unidades/día por defecto. Una subida (`videos.insert`) ha costado tradicionalmente 1.600 unidades → **≈ 6 subidas/día**. Comprueba el coste vigente en https://developers.google.com/youtube/v3/determine_quota_cost y ajústalo en `YOUTUBE_QUOTA_COST_INSERT`. Para 10 vídeos/día solicita ampliación de cuota en el mismo formulario. El panel muestra la cuota consumida y bloquea subidas que no quepan.

`YOUTUBE_API_KEY` (opcional): *Credenciales → Crear credenciales → Clave de API*, restringida a YouTube Data API v3. Se usa para tendencias (1 unidad por consulta).

## 3. Voz
- **Edge TTS (gratis, por defecto)**: sin clave; voces neuronales es-ES Álvaro (masculina) y Elvira (femenina). Es un servicio **no oficial** de Microsoft: puede dejar de funcionar sin aviso. Ideal para empezar.
- **ElevenLabs (mejor calidad, recomendado para producción)**: https://elevenlabs.io → *Profile → API Keys*. Elige dos voces de la *Voice Library* con acento de España y copia sus `voice_id` en *Configuración → Voz* (el botón «Probar conexión» de Integraciones lista tus voces). Un Short de 45 s ≈ 700 caracteres; 3 vídeos/día ≈ 65.000 caracteres/mes → plan *Creator* (≈ 22 $/mes, verifica precio y créditos).
- **OpenAI TTS**: https://platform.openai.com/api-keys. `gpt-4o-mini-tts`, céntimos por vídeo. Voces `onyx`/`nova` con instrucción de acento peninsular.
- **Piper (gratis, local, sin Internet)**: instala `piper` en el contenedor y descarga voces es_ES (p. ej. `es_ES-davefx-medium`) de https://huggingface.co/rhasspy/piper-voices. Define `PIPER_MODEL_MALE/FEMALE` con la ruta al `.onnx`.

## 4. Imágenes y vídeos con licencia
- **Pexels** (fotos y vídeos verticales, licencia Pexels: uso comercial sin atribución obligatoria): https://www.pexels.com/api/ → *Get started*.
- **Pixabay**: https://pixabay.com/api/docs/ (requiere cuenta; la clave aparece en la propia página de documentación).
- **Unsplash**: https://unsplash.com/developers → *New Application*. En modo *demo* hay 50 peticiones/hora; solicita producción para más. Requiere atribución (se añade sola a la descripción).
- **Wikimedia Commons**: sin clave; sólo se aceptan CC0, dominio público, CC BY y CC BY-SA (con atribución en la descripción).
- **Imágenes IA (OpenAI `gpt-image-1`)**: con `OPENAI_API_KEY`. ≈ 0,05–0,07 $ por imagen vertical de calidad media. Se etiquetan en pantalla y se marca `containsSyntheticMedia` en YouTube. Alternativa gratuita: gráficos originales que genera el propio sistema.

## 5. Música
No existe una API fiable de música libre para vídeo, así que la app usa **tu biblioteca**: súbela en *Configuración → Biblioteca de música* indicando licencia y atribución. Fuentes legales gratuitas: YouTube Audio Library (YouTube Studio → Biblioteca de audio), Pixabay Music. Sin pistas, los vídeos se generan sin música (voz + efectos).

## 6. Fuentes de noticias opcionales
- **Reddit**: https://www.reddit.com/prefs/apps → *create app* tipo **script**. Copia el id (bajo el nombre) y el *secret*. Pon en `REDDIT_USER_AGENT` algo como `shorts-factory/1.0 by tu_usuario`. Revisa los términos de la API de datos de Reddit: el uso comercial requiere acuerdo con Reddit.
- **NewsAPI**: https://newsapi.org/register. El plan gratuito **no permite uso en producción**; por eso viene desactivado. GDELT y Google News ya cubren esta función gratis.

## 7. Servidor y almacenamiento
- **Servidor**: un VPS con 4 vCPU y 8 GB de RAM es suficiente para 5–10 vídeos/día (≈ 15–30 €/mes en Hetzner, OVH, DigitalOcean…). Instala Docker y sigue el README.
- **Almacenamiento cloud** (opcional): Cloudflare R2 (10 GB gratis, sin coste de salida) o Backblaze B2. Rellena `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`.

## Coste mensual orientativo (3 Shorts/día)
| Configuración | Aproximado |
|---|---|
| Mínima (Claude + Edge TTS + bancos gratis + VPS) | VPS ≈ 15 € + Claude ≈ 15–60 $ |
| Recomendada (+ ElevenLabs + imágenes IA puntuales) | + ≈ 22 $ + ≈ 5–10 $ |
