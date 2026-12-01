# Versión 100 % gratis

Todo lo necesario para que la app funcione sola tiene una opción gratuita. Esto es lo que se usa y sus límites reales.

| Pieza | Opción gratis | Límites a tener en cuenta |
|---|---|---|
| Servidor 24/7 | **Oracle Cloud «Always Free»** (máquina ARM de hasta 4 núcleos y 24 GB de RAM, 200 GB de disco) | Pide tarjeta para verificar identidad (no cobra si no actualizas la cuenta). En algunas regiones no hay máquinas ARM libres y hay que reintentar otro día o elegir otra región. Oracle puede recuperar máquinas gratuitas que pasan mucho tiempo sin uso. |
| Dirección web con HTTPS | `TU-IP.sslip.io` + certificado gratuito de Let's Encrypt (automático) | Plan B si Google no acepta esa dirección para OAuth: subdominio gratuito de DuckDNS. |
| IA (elegir noticias y escribir guiones) | **Google Gemini**, plan gratuito de Google AI Studio | Límite de peticiones por minuto y por día (la app hace ~20-60 al día con 3 vídeos/día, cabe de sobra). En el plan gratis Google puede usar los textos enviados para mejorar sus productos (son noticias públicas). |
| IA de reserva | **Groq**, plan gratuito | Si Gemini llega a su límite o falla, la app pasa sola a Groq. |
| Voz | **Edge TTS** (voces neuronales Álvaro y Elvira de España) | Servicio no oficial de Microsoft: suena bien, pero podría dejar de funcionar sin aviso. Plan B gratis: Piper (local). |
| Fotos y vídeos | **Pexels** y **Pixabay** (gratis con registro) + Wikimedia Commons | Sin límites relevantes para este uso. |
| Imágenes que falten | Gráficos originales que genera la propia app | Las imágenes IA de OpenAI son de pago; están desactivadas si no hay clave. |
| Música | YouTube Audio Library / Pixabay Music (las subes en el panel) | — |
| Publicación y estadísticas | YouTube Data API + Analytics API | Gratis. ~6 subidas/día con la cuota estándar; vídeos privados hasta que Google audite el proyecto (la auditoría también es gratis). |
| Noticias | Google News, RSS de medios, GDELT, Google Trends | Gratis y sin clave. |

## Ruta gratis paso a paso (sin terminal)

1. **Código en GitHub** (lo creo yo si conectas tu GitHub).
2. **Crea la cuenta de Oracle Cloud**: https://www.oracle.com/cloud/free/ → «Start for free». Elige como región de inicio una cercana (p. ej. Madrid o Fráncfort); no se puede cambiar después.
3. **Crea la máquina**: *Compute → Instances → Create instance*.
   - Imagen: **Ubuntu 24.04**. Forma: **Ampere (VM.Standard.A1.Flex)** con **4 OCPU y 24 GB** (todo dentro del plan gratis).
   - En *Advanced options → Management → Cloud-init script* pega el contenido de `deploy/oracle-cloud-init.sh` (con la dirección de tu repositorio ya puesta).
   - Pulsa *Create*.
4. **Abre los puertos web**: en la página de la instancia, pulsa la *Subnet* → *Security List* → *Add Ingress Rules*: origen `0.0.0.0/0`, puertos de destino `80,443`.
5. Espera ~20 minutos. Tu dirección será la IP pública de la máquina con guiones + `.sslip.io`, por ejemplo `https://129-151-10-20.sslip.io`.
6. Ábrela, crea tu cuenta y sigue los **Primeros pasos** del panel:
   - Clave gratis de Gemini: https://aistudio.google.com/app/apikey → «Create API key».
   - (Opcional) clave gratis de Groq: https://console.groq.com/keys.
   - Claves gratis de Pexels y Pixabay.
   - Credenciales de Google para YouTube (el panel te guía).
   - Activa la automatización.

## Si algo no sale gratis
- Si Oracle no te da máquina ARM en tu región, puedes reintentar más tarde. Las máquinas gratis pequeñas (1 GB de RAM) **no bastan** para montar vídeos.
- Si quieres más de ~6 Shorts al día hay que pedir más cuota a YouTube (gratis, pero tarda).
