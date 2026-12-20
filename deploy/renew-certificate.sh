#!/bin/sh
set -eu
# Certbot remembers the webroot and the shortlived IP certificate profile.
# It only invokes the deploy hook after a successful renewal.
exec /opt/certbot/bin/certbot renew --cert-name taganrog-hotels --quiet \
  --deploy-hook 'cd /opt/taganrog-hotels && docker compose exec -T web nginx -s reload'
