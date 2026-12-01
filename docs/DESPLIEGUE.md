# Poner la app en Internet (sin instalar nada en tu ordenador)

La app se aloja en **Render**, un servicio en la nube. Tú solo usas el navegador: al terminar tendrás una dirección del tipo
`https://viralnews-ai.onrender.com` donde entras con tu email y contraseña, como en cualquier web.

## Lo que necesitas
- El código en un repositorio de GitHub (si me conectas tu GitHub, lo creo yo).
- Una cuenta en https://render.com (puedes entrar con tu cuenta de GitHub) con una tarjeta añadida.

## Pasos (unos 10 minutos)
1. Abre el enlace **«Deploy to Render»** del README del repositorio (o en Render: *New → Blueprint* y elige el repositorio).
2. Render lee el archivo `render.yaml` y te propone crear 3 cosas: la app, la base de datos y Redis. Pulsa **Apply / Deploy Blueprint**.
3. Espera a que el despliegue termine (la primera vez tarda unos 10 minutos porque prepara FFmpeg y el panel).
4. Abre la dirección que te da Render. La primera vez verás **«Crea tu cuenta»**: pon tu nombre, tu email y una contraseña. Esa será la cuenta propietaria.
5. Sigue el recuadro **«Primeros pasos»** del panel: pega la clave de Claude, las credenciales de Google y conecta tu canal. No hace falta tocar archivos ni reiniciar nada.

## Cuánto cuesta Render (aproximado, compruébalo en render.com/pricing)
| Pieza | Plan en `render.yaml` | Precio aprox. |
|---|---|---|
| App (panel + motor de vídeo) | Standard, 2 GB de RAM | ≈ 25 $/mes |
| Disco para los vídeos | 20 GB | ≈ 5 $/mes |
| Base de datos PostgreSQL | Basic 256 MB | ≈ 6 $/mes |
| Redis | Free | 0 $ |

Total ≈ **36 $/mes** de alojamiento, más el uso de Claude y de los servicios opcionales (ver `API_KEYS.md`).
El plan gratuito de Render no sirve: se apaga cuando nadie lo usa y no tiene disco ni memoria suficiente para montar vídeos.

## Alternativa: Railway
Railway también despliega este repositorio sin configuración (usa `railway.json` y el `Dockerfile`).
En Railway: *New Project → Deploy from GitHub repo*, después añade **PostgreSQL** y **Redis** al proyecto, conecta sus variables
`DATABASE_URL` y `REDIS_URL` al servicio, añade un **Volume** montado en `/data` y genera un dominio público.
Se paga por consumo (suele salir algo más barato que Render, pero tiene más pasos).

## Dominio propio (opcional)
En Render: *Settings → Custom Domains*. Si cambias de dirección, vuelve a copiar la nueva «URI de redirección» del panel
(*Integraciones → Canal de YouTube*) en Google Cloud.

## Seguridad
- Crea tu cuenta nada más desplegar: mientras no exista ninguna, el primero que abra la dirección podría crearla.
- Las claves que pegas en el panel se guardan cifradas en la base de datos.
- Puedes dar acceso a otras personas en *Cuenta → Personas con acceso*.
