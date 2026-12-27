#!/usr/bin/env bash
#
# Initial server setup for Vintage Shop.
# Run once on a fresh Ubuntu 22.04+ VPS as root.
#
# Usage: sudo bash deploy/setup.sh <domain> <db_password>
#

set -euo pipefail

# --- Arguments -----------------------------------------------------------

if [ $# -lt 2 ]; then
    echo "Usage: sudo bash deploy/setup.sh <domain> <db_password>"
    echo "  domain      - Your domain name (e.g. shop.example.com)"
    echo "  db_password - PostgreSQL password for vintage_shop user"
    exit 1
fi

DOMAIN="$1"
DB_PASSWORD="$2"
APP_USER="django"
APP_DIR="/srv/django/apps/vintage_shop"
REPO_URL="$(git remote get-url origin 2>/dev/null || echo 'https://github.com/OWNER/vintage_shop.git')"

echo "==> Setting up Vintage Shop on ${DOMAIN}"

# --- 1. System packages --------------------------------------------------

echo "==> Installing system packages..."
apt-get update
apt-get install -y \
    python3 python3-venv python3-pip \
    postgresql postgresql-contrib libpq-dev \
    nginx certbot python3-certbot-nginx \
    fail2ban ufw \
    git curl rsync goaccess

# --- 2. Firewall ---------------------------------------------------------

echo "==> Configuring UFW firewall..."
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable

# --- 3. Create application user ------------------------------------------

echo "==> Creating ${APP_USER} system user..."
if ! id "${APP_USER}" &>/dev/null; then
    useradd --system --no-create-home --shell /bin/bash --group www-data "${APP_USER}"
fi

# --- 4. PostgreSQL --------------------------------------------------------

echo "==> Setting up PostgreSQL database..."
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='${APP_USER}'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE USER ${APP_USER} WITH PASSWORD '${DB_PASSWORD}';"

sudo -u postgres psql -tc "SELECT 1 FROM pg_catalog.pg_database WHERE datname='${APP_USER}'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE DATABASE ${APP_USER} OWNER ${APP_USER};"

# --- 5. Clone repository -------------------------------------------------

echo "==> Cloning repository..."
APP_PARENT_DIR="$(dirname "${APP_DIR}")"
mkdir -p "${APP_PARENT_DIR}"

# Ensure the app user can traverse parent directories and read/write APP_DIR
chmod 755 /srv/django "${APP_PARENT_DIR}" || true
if [ -d "${APP_DIR}" ]; then
    chown -R "${APP_USER}:www-data" "${APP_DIR}"
fi

if [ ! -d "${APP_DIR}" ]; then
    mkdir -p "${APP_DIR}"
    chown "${APP_USER}:www-data" "${APP_DIR}"
    sudo -u "${APP_USER}" git clone "${REPO_URL}" "${APP_DIR}"
else
    echo "    Repository already exists, pulling latest..."
    sudo -u "${APP_USER}" git -C "${APP_DIR}" pull origin main
fi

# --- 6. Python virtualenv + dependencies ---------------------------------

echo "==> Setting up Python environment..."
sudo -u "${APP_USER}" python3 -m venv "${APP_DIR}/venv"
sudo -u "${APP_USER}" "${APP_DIR}/venv/bin/pip" install --upgrade pip
sudo -u "${APP_USER}" "${APP_DIR}/venv/bin/pip" install -r "${APP_DIR}/requirements.txt"

# --- 7. Production .env ---------------------------------------------------

echo "==> Generating production .env..."
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(50))")

if [ ! -f "${APP_DIR}/.env" ]; then
    cat > "${APP_DIR}/.env" <<ENVEOF
DEBUG=False
SECRET_KEY=${SECRET_KEY}
ALLOWED_HOSTS=${DOMAIN},www.${DOMAIN}

DB_NAME=${APP_USER}
DB_USER=${APP_USER}
DB_PASSWORD=${DB_PASSWORD}
DB_HOST=127.0.0.1
DB_PORT=5432

# SMTP server for outgoing email
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=noreply@${DOMAIN}
# Emailed a traceback on every site error (comma-separated)
ADMINS=

CSRF_TRUSTED_ORIGINS=https://www.${DOMAIN},https://${DOMAIN}
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True

# django.contrib.sites — must match the id of the site row in the DB
SITE_ID=1

# Social Auth — Apple (Google and Facebook are configured via Django admin)
APPLE_CLIENT_ID=
APPLE_KEY_ID=
APPLE_SECRET=
APPLE_PRIVATE_KEY=
ENVEOF
    chown "${APP_USER}:www-data" "${APP_DIR}/.env"
    chmod 640 "${APP_DIR}/.env"
    echo "    .env created — edit it to add the EMAIL_* (SMTP) settings and social auth credentials."
else
    echo "    .env already exists, skipping."
fi

# --- 8. Required directories ---------------------------------------------

echo "==> Creating application directories..."
sudo -u "${APP_USER}" mkdir -p "${APP_DIR}/logs" "${APP_DIR}/media" "${APP_DIR}/static" "${APP_DIR}/staticfiles"

# --- 9. Django migrate + collectstatic ------------------------------------

echo "==> Running Django migrations and collectstatic..."
sudo -u "${APP_USER}" "${APP_DIR}/venv/bin/python" "${APP_DIR}/manage.py" migrate --no-input

echo "==> Configuring django.contrib.sites..."
sudo -u "${APP_USER}" "${APP_DIR}/venv/bin/python" "${APP_DIR}/manage.py" shell -c "
from django.contrib.sites.models import Site
from django.conf import settings
site, _ = Site.objects.update_or_create(
    id=settings.SITE_ID,
    defaults={'domain': '${DOMAIN}', 'name': 'Vintage Shop'},
)
print(f'    Site configured: id={site.id}, domain={site.domain}')
"
sudo -u "${APP_USER}" "${APP_DIR}/venv/bin/python" "${APP_DIR}/manage.py" collectstatic --no-input --clear
chown -R "${APP_USER}:www-data" "${APP_DIR}/staticfiles"
find "${APP_DIR}/staticfiles" -type d -exec chmod 755 {} +
find "${APP_DIR}/staticfiles" -type f -exec chmod 644 {} +
if [ ! -f "${APP_DIR}/staticfiles/admin/css/base.css" ]; then
    echo "ERROR: Admin static CSS was not collected to ${APP_DIR}/staticfiles/admin/css/base.css"
    exit 1
fi

# --- 10. Systemd service --------------------------------------------------

echo "==> Installing systemd service..."
cp "${APP_DIR}/deploy/vintage_shop.service" /etc/systemd/system/vintage_shop.service
systemctl daemon-reload
systemctl enable vintage_shop
systemctl start vintage_shop

# --- 11. Sudoers for deploy user ------------------------------------------

echo "==> Configuring sudoers for deploys..."
cat > /etc/sudoers.d/vintage_shop <<SUDOEOF
${APP_USER} ALL=(ALL) NOPASSWD: /bin/systemctl restart vintage_shop
${APP_USER} ALL=(ALL) NOPASSWD: /bin/systemctl status vintage_shop
SUDOEOF
chmod 440 /etc/sudoers.d/vintage_shop

# --- 12. SSL certificate --------------------------------------------------

echo "==> Obtaining SSL certificate (before Nginx site config)..."

echo "==> Verifying DNS for ${DOMAIN} and www.${DOMAIN}..."
if ! getent ahosts "${DOMAIN}" > /dev/null 2>&1; then
    echo "ERROR: ${DOMAIN} does not resolve in DNS yet (NXDOMAIN)."
    echo "Create an A record pointing ${DOMAIN} to this server, then rerun setup."
    exit 1
fi
if ! getent ahosts "www.${DOMAIN}" > /dev/null 2>&1; then
    echo "ERROR: www.${DOMAIN} does not resolve in DNS yet (NXDOMAIN)."
    echo "Create an A record pointing www.${DOMAIN} to this server, then rerun setup."
    exit 1
fi

echo "==> Stopping nginx and waiting for ports to be released..."
systemctl stop nginx 2>/dev/null || true
pkill -f nginx 2>/dev/null || true
for i in $(seq 1 15); do
    ss -tlnp | grep -qE ':80 |:443 ' || break
    sleep 1
done
if ss -tlnp | grep -qE ':80 |:443 '; then
    echo "ERROR: Ports 80/443 still in use after stopping nginx. Check: ss -tlnp"
    exit 1
fi

if ! certbot certonly --standalone --preferred-challenges http \
    -d "${DOMAIN}" -d "www.${DOMAIN}" --non-interactive --agree-tos \
    --register-unsafely-without-email; then
    echo "ERROR: Certbot failed. Check DNS for ${DOMAIN} / www.${DOMAIN} and port 80 reachability, then retry."
    exit 1
fi

echo "==> Ensuring Certbot TLS config files exist..."
if [ ! -f /etc/letsencrypt/options-ssl-nginx.conf ]; then
    curl -fsSL \
        https://raw.githubusercontent.com/certbot/certbot/master/certbot-nginx/certbot_nginx/_internal/tls_configs/options-ssl-nginx.conf \
        -o /etc/letsencrypt/options-ssl-nginx.conf
fi

if [ ! -f /etc/letsencrypt/ssl-dhparams.pem ]; then
    curl -fsSL \
        https://raw.githubusercontent.com/certbot/certbot/master/certbot/certbot/ssl-dhparams.pem \
        -o /etc/letsencrypt/ssl-dhparams.pem
fi

# --- 13. Nginx ------------------------------------------------------------

echo "==> Configuring Nginx..."
# Ensure Nginx (www-data) can traverse parent app directories for static/media
chgrp www-data /srv/django /srv/django/apps "${APP_DIR}"
chmod 750 /srv/django /srv/django/apps "${APP_DIR}"

sed "s/DOMAIN_PLACEHOLDER/${DOMAIN}/g" "${APP_DIR}/deploy/nginx.conf" \
    > "/etc/nginx/sites-available/vintage_shop.conf"

ln -sf /etc/nginx/sites-available/vintage_shop.conf /etc/nginx/sites-enabled/vintage_shop.conf
rm -f /etc/nginx/sites-enabled/default

nginx -t
systemctl restart nginx

# --- 14. Certbot renewal hooks (standalone safety) ------------------------

echo "==> Installing safe Certbot renewal hooks..."
mkdir -p /etc/letsencrypt/renewal-hooks/pre /etc/letsencrypt/renewal-hooks/post

cat > /etc/letsencrypt/renewal-hooks/pre/10-stop-nginx.sh <<'HOOKPRE'
#!/usr/bin/env bash
set -euo pipefail

STATE_FILE="/run/certbot-nginx-running"

if systemctl is-active --quiet nginx; then
    systemctl stop nginx
    touch "${STATE_FILE}"
fi
HOOKPRE
chmod 755 /etc/letsencrypt/renewal-hooks/pre/10-stop-nginx.sh

cat > /etc/letsencrypt/renewal-hooks/post/10-start-nginx.sh <<'HOOKPOST'
#!/usr/bin/env bash
set -euo pipefail

STATE_FILE="/run/certbot-nginx-running"

if [ -f "${STATE_FILE}" ]; then
    systemctl restart nginx
    rm -f "${STATE_FILE}"
fi
HOOKPOST
chmod 755 /etc/letsencrypt/renewal-hooks/post/10-start-nginx.sh

# --- 15. Daily traffic report (GoAccess) ---------------------------------

echo "==> Installing daily GoAccess report at /stats/..."
# Copied out of the repo so root never runs a file the app user can edit
install -m 755 "${APP_DIR}/deploy/goaccess-report.sh" /usr/local/bin/goaccess-report.sh
install -m 644 "${APP_DIR}/deploy/goaccess.cron" /etc/cron.d/goaccess-report

STATS_PASSWORD=""
if [ ! -f /etc/nginx/stats.htpasswd ]; then
    STATS_PASSWORD="$(openssl rand -base64 18)"
    printf 'admin:%s\n' "$(openssl passwd -apr1 "${STATS_PASSWORD}")" > /etc/nginx/stats.htpasswd
    chown root:www-data /etc/nginx/stats.htpasswd
    chmod 640 /etc/nginx/stats.htpasswd
fi
# First report now; fails harmlessly while the log is still empty
/usr/local/bin/goaccess-report.sh || true

# --- 16. Nightly database backup -----------------------------------------

echo "==> Installing nightly database backup..."
install -m 755 "${APP_DIR}/deploy/backup-db.sh" /usr/local/bin/backup-db.sh
install -m 644 "${APP_DIR}/deploy/backup-db.cron" /etc/cron.d/backup-db
/usr/local/bin/backup-db.sh

# --- 17. Hourly listing expiry -------------------------------------------

echo "==> Installing hourly listing expiry..."
# Runs as the app user, so it can stay pointed at the repo checkout
install -m 644 "${APP_DIR}/deploy/expire-listings.cron" /etc/cron.d/expire-listings

# --- 18. Daily purge of unsaved photo uploads ----------------------------

echo "==> Installing daily purge of unsaved photo uploads..."
install -m 644 "${APP_DIR}/deploy/purge-photo-uploads.cron" /etc/cron.d/purge-photo-uploads

# --- Done -----------------------------------------------------------------

echo ""
echo "=========================================="
echo "  Setup complete!"
echo "=========================================="
echo ""
echo "Post-setup checklist:"
echo "  1. Edit ${APP_DIR}/.env and fill in the EMAIL_* (SMTP) settings"
echo "  2. Create a superuser:"
echo "     sudo -u ${APP_USER} ${APP_DIR}/venv/bin/python ${APP_DIR}/manage.py createsuperuser"
echo "  3. Verify the site is running: curl -I https://www.${DOMAIN}"
echo "  4. Check service status: systemctl status vintage_shop"
echo "  5. Set ADMINS=you@example.com in .env to get an email for every site error"
echo "  6. Add https://www.${DOMAIN}/health/ to an uptime monitor (e.g. UptimeRobot)"
echo "  7. Copy /var/backups/vintage_shop off the server (VPS snapshots or rclone)"
echo ""
echo "Social login setup (https://${DOMAIN}/admin/):"
echo "  8. Google login:"
echo "     - Go to Social applications → Add → Google"
echo "     - Paste Client ID and Secret Key from Google Cloud Console"
echo "     - Move '${DOMAIN}' from Available to Chosen sites → Save"
echo "  9. Facebook login (same steps, provider = Facebook)"
echo "  10. Apple login:"
echo "     - Fill APPLE_CLIENT_ID, APPLE_KEY_ID, APPLE_SECRET, APPLE_PRIVATE_KEY in .env"
echo "     - Go to Social applications → Add → Apple, move site → Save"
echo "     - Requires a paid Apple Developer account and HTTPS domain"
echo "  11. Verify buttons appear on the login page: https://${DOMAIN}/auth/login/"
echo ""
echo "Traffic report (updated daily at 04:15): https://www.${DOMAIN}/stats/"
if [ -n "${STATS_PASSWORD}" ]; then
    echo "  Login: admin / ${STATS_PASSWORD}   (save it now, it is not shown again)"
fi
echo ""
