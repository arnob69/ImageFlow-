#!/usr/bin/env bash
# Image Flow installer for Ubuntu 22.04 / 24.04 (DigitalOcean droplet, IP address, plain http).
#
# Usage (from inside the unzipped project folder):
#   sudo bash deploy/install_ubuntu.sh            # finds the server's IP for you
#   sudo bash deploy/install_ubuntu.sh 203.0.113.7
#   sudo bash deploy/install_ubuntu.sh --replace django-ip     # replace this nginx site, no questions about sites
#   sudo bash deploy/install_ubuntu.sh --yes                   # answer "yes" to the safe questions
#
# Other nginx sites on the server (for example a WordPress site with its own domain) are never touched.
# Safe to run again: it updates the code and restarts the Image Flow services.
set -euo pipefail

APP_USER=imageflow
BASE=/srv/imageflow
APP_DIR=$BASE/app
DATA_DIR=$BASE/data
VENV=$BASE/venv
BROWSERS="${BROWSERS:-/opt/ms-playwright}"
# Ports used inside the server only. Change them if something else already uses them:
#   sudo env IMAGEFLOW_WEB_PORT=8110 IMAGEFLOW_RENDER_PORT=8181 bash deploy/install_ubuntu.sh
WEB_PORT="${IMAGEFLOW_WEB_PORT:-8010}"
RENDER_PORT="${IMAGEFLOW_RENDER_PORT:-8081}"

ASSUME_YES=0
SERVER_IP=""
REPLACE_SITES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --yes|-y) ASSUME_YES=1 ;;
    --replace) shift; REPLACE_SITES+=("${1:-}") ;;
    --replace=*) REPLACE_SITES+=("${1#--replace=}") ;;
    *) SERVER_IP="$1" ;;
  esac
  shift
done

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
note() { printf '    %s\n' "$*"; }
fail() { printf '\n\033[31mError: %s\033[0m\n' "$*" >&2; exit 1; }

ask() {
  [ "$ASSUME_YES" = 1 ] && return 0
  if [ ! -t 0 ] && [ ! -r /dev/tty ]; then return 1; fi
  local reply
  read -r -p "    $1 [y/N] " reply </dev/tty || return 1
  [[ "$reply" =~ ^[Yy] ]]
}

# Questions about stopping other services are never answered "yes" automatically.
ask_strict() {
  [ "$ASSUME_YES" = 1 ] && return 1
  ask "$1"
}

[ "$(id -u)" = 0 ] || exec sudo bash "$0" "$@"

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$SRC/manage.py" ] || fail "Run this from the Image Flow project folder (manage.py not found in $SRC)."

# ---------------------------------------------------------------- server address
if [ -z "$SERVER_IP" ]; then
  SERVER_IP="$(curl -fsS --max-time 3 http://169.254.169.254/metadata/v1/interfaces/public/0/ipv4/address 2>/dev/null || true)"
  [ -n "$SERVER_IP" ] || SERVER_IP="$(curl -fsS --max-time 4 https://api.ipify.org 2>/dev/null || true)"
  [ -n "$SERVER_IP" ] || SERVER_IP="$(hostname -I | awk '{print $1}')"
fi
say "Installing Image Flow for http://$SERVER_IP/"

# ---------------------------------------------------------------- packages
say "Installing system packages (FFmpeg, Redis, nginx)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ffmpeg redis-server nginx rsync curl ca-certificates software-properties-common cron >/dev/null

# ---------------------------------------------------------------- python 3.12+
say "Checking Python (Django 6 needs 3.12 or newer)"
PYBIN=""
for candidate in python3.13 python3.12 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'; then
    PYBIN="$(command -v "$candidate")"; break
  fi
done
if [ -z "$PYBIN" ]; then
  note "This Ubuntu has an older Python. Adding Python 3.12 from the deadsnakes repository."
  add-apt-repository -y ppa:deadsnakes/ppa >/dev/null
  apt-get update -qq
  apt-get install -y -qq python3.12 python3.12-venv >/dev/null
  PYBIN="$(command -v python3.12)"
fi
if ! "$PYBIN" -c 'import venv, ensurepip' >/dev/null 2>&1; then
  apt-get install -y -qq "$(basename "$PYBIN")-venv" >/dev/null 2>&1 || apt-get install -y -qq python3-venv >/dev/null
fi
note "Using $("$PYBIN" --version)"

# ---------------------------------------------------------------- swap for small droplets
MEM_MB="$(awk '/MemTotal/ {printf "%d", $2/1024}' /proc/meminfo)"
SWAP_MB="$(awk '/SwapTotal/ {printf "%d", $2/1024}' /proc/meminfo)"
if [ "$MEM_MB" -lt 1800 ] && [ "$SWAP_MB" -eq 0 ]; then
  say "This server has ${MEM_MB} MB of memory"
  note "Rendering a video opens a browser, which needs memory. A 2 GB swap file prevents crashes."
  if ask "Create a 2 GB swap file?"; then
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
    note "Swap enabled."
  fi
fi

# ---------------------------------------------------------------- user and folders
say "Setting up the app user and folders"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --create-home --home-dir "$BASE" --shell /usr/sbin/nologin "$APP_USER"
mkdir -p "$APP_DIR" "$DATA_DIR"
chmod 755 "$BASE"   # nginx must be able to read the media and exports folders

say "Copying the project to $APP_DIR"
rsync -a --delete \
  --exclude '.git' --exclude '__pycache__' --exclude '*.pyc' --exclude '.venv' \
  --exclude 'db.sqlite3' --exclude 'media' --exclude 'exports' \
  --exclude 'staticfiles' --exclude '.env' \
  "$SRC/" "$APP_DIR/"
chown -R "$APP_USER":"$APP_USER" "$BASE"

# ---------------------------------------------------------------- python packages
say "Installing Python packages (this takes a minute)"
[ -x "$VENV/bin/python" ] || runuser -u "$APP_USER" -- env HOME="$BASE" "$PYBIN" -m venv "$VENV"
runuser -u "$APP_USER" -- env HOME="$BASE" "$VENV/bin/pip" install -q --upgrade pip
runuser -u "$APP_USER" -- env HOME="$BASE" "$VENV/bin/pip" install -q -r "$APP_DIR/requirements.txt"

# ---------------------------------------------------------------- chromium
if [ "${SKIP_BROWSER_INSTALL:-0}" = 1 ]; then
  say "Skipping the Chromium download (SKIP_BROWSER_INSTALL=1)"
else
  say "Installing Chromium for video export (a few minutes the first time)"
  mkdir -p "$BROWSERS"
  PLAYWRIGHT_BROWSERS_PATH="$BROWSERS" "$VENV/bin/playwright" install --with-deps chromium
  chmod -R o+rX "$BROWSERS"
fi

# ---------------------------------------------------------------- settings file
say "Writing settings"
ENV_FILE="$APP_DIR/.env"
touch "$ENV_FILE"
set_env() {  # set_env KEY VALUE (replaces the line if it exists)
  if grep -q "^$1=" "$ENV_FILE"; then
    sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
  else
    echo "$1=$2" >> "$ENV_FILE"
  fi
}
if ! grep -q '^DJANGO_SECRET_KEY=' "$ENV_FILE"; then
  set_env DJANGO_SECRET_KEY "$("$PYBIN" -c 'import secrets; print(secrets.token_urlsafe(50))')"
fi
set_env DJANGO_DEBUG 0
set_env DJANGO_ALLOWED_HOSTS "$SERVER_IP,127.0.0.1,localhost"
set_env DJANGO_CSRF_TRUSTED_ORIGINS "http://$SERVER_IP"
set_env IMAGEFLOW_BEHIND_PROXY 1
set_env IMAGEFLOW_SECURE_COOKIES 0     # there is no https yet
chown "$APP_USER":"$APP_USER" "$ENV_FILE"
chmod 600 "$ENV_FILE"

# A small helper so you can run manage.py with the right settings
cat > "$BASE/manage.sh" <<MANAGE
#!/usr/bin/env bash
set -a; . $APP_DIR/.env; set +a
export HOME=$BASE IMAGEFLOW_DATA_DIR=$DATA_DIR IMAGEFLOW_EXPORT_BACKEND=rq IMAGEFLOW_RENDER_BASE_URL=http://127.0.0.1:$RENDER_PORT PLAYWRIGHT_BROWSERS_PATH=$BROWSERS
cd $APP_DIR
exec $VENV/bin/python manage.py "\$@"
MANAGE
chmod 755 "$BASE/manage.sh"
chown "$APP_USER":"$APP_USER" "$BASE/manage.sh"

say "Preparing the database and static files"
runuser -u "$APP_USER" -- "$BASE/manage.sh" migrate --noinput -v 0
runuser -u "$APP_USER" -- "$BASE/manage.sh" collectstatic --noinput -v 0
runuser -u "$APP_USER" -- "$BASE/manage.sh" seed_catalog

# ---------------------------------------------------------------- services
say "Starting Image Flow (web + export worker)"
# On a first install, make sure the two internal ports are free (other apps on this server may use them).
if [ ! -f /etc/systemd/system/imageflow-web.service ]; then
  for port in "$WEB_PORT" "$RENDER_PORT"; do
    if [ -n "$(ss -ltnH "sport = :$port" 2>/dev/null)" ]; then
      fail "Port $port is already used by another program on this server. Pick other ports and run again:
    sudo env IMAGEFLOW_WEB_PORT=8110 IMAGEFLOW_RENDER_PORT=8181 bash deploy/install_ubuntu.sh"
    fi
  done
fi
for unit in imageflow-web imageflow-worker; do
  sed -e "s|/opt/ms-playwright|$BROWSERS|g" -e "s|127.0.0.1:8010|127.0.0.1:$WEB_PORT|g" \
      -e "s|127.0.0.1:8081|127.0.0.1:$RENDER_PORT|g" "$SRC/deploy/$unit.service" > "/etc/systemd/system/$unit.service"
done
systemctl daemon-reload
# Redis may already be used by another app (for example a WordPress cache). Never restart it.
systemctl enable --now redis-server >/dev/null 2>&1 || true
systemctl enable imageflow-web imageflow-worker >/dev/null 2>&1
systemctl restart imageflow-web imageflow-worker

cat > /etc/cron.d/imageflow-cleanup <<CRON
# Delete old exports and uploads every night
0 3 * * * $APP_USER $BASE/manage.sh cleanup_files >/dev/null 2>&1
CRON
chmod 644 /etc/cron.d/imageflow-cleanup

# ---------------------------------------------------------------- nginx sites
say "Looking at the nginx sites on this server"

site_names() {  # the server_name values of one enabled site
  local file
  file="$(readlink -f "/etc/nginx/sites-enabled/$1" 2>/dev/null || true)"
  [ -f "$file" ] || return 0
  sed 's/#.*$//' "$file" | grep -oE 'server_name[[:space:]]+[^;]+;' \
    | sed -E 's/^server_name[[:space:]]+//; s/;$//' | tr '\n' ' ' || true
}

# A site that only answers to an IP address (or "_") looks like a starter or test site.
looks_like_starter() {
  local token found=0
  for token in $(site_names "$1"); do
    found=1
    [[ "$token" =~ ^[0-9.]+$ || "$token" == "_" || "$token" == "localhost" ]] || return 1
  done
  [ "$found" = 1 ]
}

SITES=()
for entry in /etc/nginx/sites-enabled/*; do
  { [ -e "$entry" ] || [ -L "$entry" ]; } || continue
  [ "$(basename "$entry")" = imageflow ] && continue
  SITES+=("$(basename "$entry")")
done

PICKED=()
if [ "${#SITES[@]}" -gt 0 ]; then
  note "Image Flow will answer on http://$SERVER_IP/ . Only a site you pick below is switched off."
  note "Every other site stays exactly as it is."
  echo
  DEFAULTS=()
  for i in "${!SITES[@]}"; do
    name="${SITES[$i]}"
    tag=""
    if looks_like_starter "$name"; then tag="  <- looks like a starter/test site"; DEFAULTS+=("$((i + 1))"); fi
    printf '      %d) %-28s server_name: %s%s\n' "$((i + 1))" "$name" "$(site_names "$name")" "$tag"
  done
  echo

  if [ "${#REPLACE_SITES[@]}" -gt 0 ]; then
    for want in "${REPLACE_SITES[@]}"; do
      found=0
      for name in "${SITES[@]}"; do [ "$name" = "$want" ] && { PICKED+=("$name"); found=1; }; done
      [ "$found" = 1 ] || fail "There is no enabled nginx site called '$want'."
    done
  elif [ "$ASSUME_YES" = 1 ]; then
    for n in "${DEFAULTS[@]}"; do PICKED+=("${SITES[$((n - 1))]}"); done
  else
    DEFAULT_TEXT="${DEFAULTS[*]:-none}"
    DEFAULT_TEXT="${DEFAULT_TEXT// /,}"
    CHOICE=""
    read -r -p "    Number(s) of the site(s) to replace, separated by commas (Enter = $DEFAULT_TEXT, 0 = none): " CHOICE </dev/tty || CHOICE=""
    if [ -z "$CHOICE" ]; then CHOICE="${DEFAULTS[*]:-0}"; fi
    CHOICE="${CHOICE//,/ }"
    for n in $CHOICE; do
      [ "$n" = 0 ] && continue
      [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 1 ] && [ "$n" -le "${#SITES[@]}" ] || fail "'$n' is not one of the numbers above."
      PICKED+=("${SITES[$((n - 1))]}")
    done
  fi

  if [ "${#PICKED[@]}" -gt 0 ]; then
    BACKUP="/root/old-nginx-sites-$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$BACKUP"
    for name in "${PICKED[@]}"; do
      mv "/etc/nginx/sites-enabled/$name" "$BACKUP/"
      note "Switched off '$name' (link kept in $BACKUP)"
    done
  else
    note "No site will be replaced."
  fi

  # Another site that answers to this exact IP would win over Image Flow.
  for name in "${SITES[@]}"; do
    [ -e "/etc/nginx/sites-enabled/$name" ] || [ -L "/etc/nginx/sites-enabled/$name" ] || continue
    for token in $(site_names "$name"); do
      [ "$token" = "$SERVER_IP" ] && fail "The nginx site '$name' also answers to $SERVER_IP, so it would hide Image Flow. Run again and pick it to be replaced."
    done
  done
fi

# Image Flow answers only to this server's IP address, so it never competes with sites that have their own domain.
IPV6_LISTEN=""
[ -e /proc/net/if_inet6 ] && IPV6_LISTEN="listen [::]:80;"

cat > /etc/nginx/sites-available/imageflow <<NGINX
# Image Flow (beta, plain http on the server's IP address)
server {
    listen 80;
    $IPV6_LISTEN
    server_name $SERVER_IP;
    client_max_body_size 30m;

    location /media/   { alias $DATA_DIR/media/;   expires 7d; }
    location /exports/ { alias $DATA_DIR/exports/; }

    location / {
        proxy_pass http://127.0.0.1:$WEB_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}

# Address the export worker uses. Only reachable from this server.
server {
    listen 127.0.0.1:$RENDER_PORT;
    server_name _;
    client_max_body_size 30m;

    location /media/   { alias $DATA_DIR/media/; }
    location /exports/ { alias $DATA_DIR/exports/; }

    location / {
        proxy_pass http://127.0.0.1:$WEB_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto http;
    }
}
NGINX
ln -sf /etc/nginx/sites-available/imageflow /etc/nginx/sites-enabled/imageflow
NGINX_TEST="$(nginx -t 2>&1)" || {
  echo "$NGINX_TEST"
  rm -f /etc/nginx/sites-enabled/imageflow
  fail "nginx did not accept the new site, so it was left switched off. Your other sites were not changed. The message above says why."
}
if echo "$NGINX_TEST" | grep -q "conflicting server name \"$SERVER_IP\""; then
  rm -f /etc/nginx/sites-enabled/imageflow
  fail "Another nginx site already answers to $SERVER_IP, so Image Flow would be hidden. Run this script again and pick that site to be replaced."
fi
systemctl enable nginx >/dev/null 2>&1 || true
# reload keeps other sites online; it does not restart nginx
systemctl reload-or-restart nginx

# ---------------------------------------------------------------- the old site's service
OLD_SERVICES="$(systemctl list-units --type=service --no-legend 2>/dev/null | awk '{print $1}' | grep -Ei 'gunicorn|django|uwsgi' | grep -v '^imageflow-' || true)"
if [ -n "$OLD_SERVICES" ]; then
  say "Other Python web services are running on this server"
  note "Stopping the old starter site's service frees memory. Leave anything that belongs to another site."
  for svc in $OLD_SERVICES; do
    folder="$(systemctl show -p WorkingDirectory --value "$svc" 2>/dev/null || true)"
    note "$svc   (folder: ${folder:-unknown})"
    if ask_strict "Stop and disable $svc? (its files are kept)"; then
      systemctl disable --now "$svc" >/dev/null 2>&1 || true
    fi
  done
fi

# ---------------------------------------------------------------- firewall
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  say "Opening port 80 in the firewall"
  ufw allow OpenSSH >/dev/null || true
  ufw allow 80/tcp >/dev/null
fi

# ---------------------------------------------------------------- checks
say "Checking that everything works"
for _ in $(seq 1 30); do
  curl -fsS -o /dev/null "http://127.0.0.1/healthz/" 2>/dev/null && break
  sleep 1
done
runuser -u "$APP_USER" -- "$BASE/manage.sh" check_export || true

cat <<DONE

Image Flow is installed.

  Open it:        http://$SERVER_IP/
  Admin login:    sudo -u $APP_USER $BASE/manage.sh createsuperuser
                  then visit http://$SERVER_IP/studio/admin/
  Logs:           journalctl -u imageflow-web -f      journalctl -u imageflow-worker -f
  Update later:   upload the new project, then run this script again.

If the page does not open from your computer, check the DigitalOcean Cloud Firewall
(if you use one) and allow inbound HTTP on port 80.
DONE

if [ "$ASSUME_YES" != 1 ] && [ -r /dev/tty ]; then
  if ask "Create your admin login now?"; then
    runuser -u "$APP_USER" -- "$BASE/manage.sh" createsuperuser </dev/tty || true
  fi
fi
