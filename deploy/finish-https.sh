#!/bin/sh
set -eu
cd /opt/taganrog-hotels
mkdir -p acme
if ! docker compose ps --status running --services | grep -qx web; then
  if docker container inspect taganrog-acme-bootstrap >/dev/null 2>&1; then
    docker start taganrog-acme-bootstrap >/dev/null
  else
    docker run -d --name taganrog-acme-bootstrap --restart unless-stopped \
      --log-opt max-size=5m --log-opt max-file=2 -p 80:80 \
      -v /opt/taganrog-hotels/acme:/var/www/acme:ro \
      -v /opt/taganrog-hotels/deploy/bootstrap-nginx.conf:/etc/nginx/conf.d/default.conf:ro \
      nginx:1.28-alpine >/dev/null
  fi
fi
/opt/certbot/bin/certbot certonly --webroot -w /opt/taganrog-hotels/acme \
  --ip-address 178.72.187.127 --required-profile shortlived \
  --cert-name taganrog-hotels --agree-tos --register-unsafely-without-email --non-interactive
if docker container inspect taganrog-acme-bootstrap >/dev/null 2>&1; then
  docker rm -f taganrog-acme-bootstrap >/dev/null
fi
if [ -f compose.override.yaml ]; then
  if grep -q '^# Managed temporary HTTP configuration' compose.override.yaml; then
    mv compose.override.yaml compose.http.disabled.yaml
  else
    echo 'Inspect the unmanaged compose.override.yaml before enabling HTTPS.' >&2
    exit 1
  fi
fi
docker compose up -d --no-build
docker compose exec -T web nginx -t
chmod 755 deploy/renew-certificate.sh
install -m 644 deploy/taganrog-certificate.service /etc/systemd/system/
install -m 644 deploy/taganrog-certificate.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now taganrog-certificate.timer
curl --fail --silent --show-error --retry 5 --retry-connrefused --retry-delay 1 \
  --resolve 178.72.187.127:443:127.0.0.1 https://178.72.187.127/api/health
