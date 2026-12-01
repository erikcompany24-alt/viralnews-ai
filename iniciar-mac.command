#!/bin/bash
cd "$(dirname "$0")"
echo "Arrancando ViralNews AI... la primera vez tarda unos 15-20 minutos."
docker compose -f docker-compose.local.yml up -d --build && open http://localhost:10000
