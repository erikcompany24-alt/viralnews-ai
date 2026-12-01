#!/bin/bash
# =====================================================================
#  Instalación automática de ViralNews AI en una VM de Oracle Cloud (Always Free).
#  Pega este script en "Mostrar opciones avanzadas → Gestión → Script de cloud-init"
#  al crear la instancia. No hace falta abrir ningún terminal.
#  Tarda ~15-20 minutos en estar lista tras arrancar la VM.
# =====================================================================
set -euxo pipefail
REPO_URL="https://github.com/erikcompany24-alt/viralnews-ai.git"          # dirección del repositorio en GitHub
APP_DIR=/opt/viralnews
exec > /var/log/viralnews-install.log 2>&1

# 1) Docker
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker

# 2) Abrir los puertos web en el cortafuegos interno de la imagen de Oracle
iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT || true
iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT || true
(apt-get install -y iptables-persistent && netfilter-persistent save) || true

# 3) Dominio HTTPS gratuito basado en la IP pública (p. ej. 129-151-1-2.sslip.io)
IP=$(curl -fsS https://api.ipify.org || curl -fsS https://ifconfig.me)
DOMAIN="${IP//./-}.sslip.io"

# 4) Código y configuración
git clone "$REPO_URL" "$APP_DIR"
cd "$APP_DIR"
cat > .env <<ENV
POSTGRES_PASSWORD=$(openssl rand -hex 16)
SITE_DOMAIN=$DOMAIN
PUBLIC_BASE_URL=https://$DOMAIN
API_BASE_URL=https://$DOMAIN
TIMEZONE=Europe/Madrid
ENV

# 5) Arranque (se reinicia solo si la VM se reinicia)
docker compose -f docker-compose.free.yml up -d --build
echo "LISTO: abre https://$DOMAIN" > /root/VIRALNEWS_URL.txt
