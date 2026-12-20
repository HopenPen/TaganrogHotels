#!/bin/sh
set -eu
cd /opt/taganrog-hotels
if [ -f compose.override.yaml ] && ! grep -q '^# Managed temporary HTTP configuration' compose.override.yaml; then
  echo 'An unmanaged compose.override.yaml exists; inspect it before continuing.' >&2
  exit 1
fi
docker compose -f compose.yaml -f deploy/compose.http.yaml config --quiet
docker compose build api web
mkdir -p acme
cp deploy/compose.http.yaml compose.override.yaml
if docker container inspect taganrog-acme-bootstrap >/dev/null 2>&1; then
  docker rm -f taganrog-acme-bootstrap >/dev/null
fi
docker compose up -d --no-build --wait --wait-timeout 120
docker compose exec -T web nginx -t
curl --fail --silent --show-error http://127.0.0.1/api/health
printf '\nTemporary HTTP deployment is running. Payments are disabled.\n'
