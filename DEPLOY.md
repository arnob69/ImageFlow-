# Deploying Image Flow

**Visitors install nothing.** Exports are rendered on your server (Chromium + FFmpeg), then the visitor
downloads the finished MP4 or GIF from the browser. Chromium, FFmpeg and Redis only need to exist on the server,
and the installer below sets them up for you.

---

## Beta on a DigitalOcean droplet, by IP address (no domain)

This replaces the starter Django site that is on the droplet now. It uses plain `http://YOUR_IP/`. Other sites on the
server (for example a WordPress site with its own domain) are left exactly as they are.

**What you need:** an Ubuntu 22.04 or 24.04 droplet. 2 GB RAM and 2 vCPU is a comfortable size, because each export
opens a browser. A 1 GB droplet works if you accept the swap file the installer offers, but exports will be slower.

### 1. Upload the project

On your computer:

```bash
scp imageflow.zip root@YOUR_IP:/root/
```

### 2. Run the installer

On the server:

```bash
ssh root@YOUR_IP
apt-get install -y unzip
unzip imageflow.zip && cd imageflow
sudo bash deploy/install_ubuntu.sh
```

The first run takes a few minutes (it downloads Chromium). The script asks a few questions:

| It asks | Answer |
|---|---|
| Create a 2 GB swap file? (only on small servers) | yes |
| Number(s) of the site(s) to replace | It lists every enabled nginx site with its `server_name`. Sites that only answer to an IP address are marked as starter sites and are the default. **Press Enter to replace that one only.** A site with its own domain is never replaced unless you type its number |
| Stop and disable `gunicorn.service`? | yes only if its folder is the old starter site. It shows the folder. Say no to anything that belongs to another site |
| Create your admin login now? | yes, choose a strong password |

The site you replace is not deleted: its nginx link is moved to `/root/old-nginx-sites-DATE`.

You can skip the questions about sites with `sudo bash deploy/install_ubuntu.sh --replace django-ip`.

When it finishes, open `http://YOUR_IP/`. If you have a DigitalOcean Cloud Firewall, allow inbound HTTP (port 80).

### What the installer does

- Installs FFmpeg, Redis and nginx. Redis only listens on the server itself.
- Installs Python 3.12 if the server has an older one (Django 6 needs 3.12 or newer, and Ubuntu 22.04 ships 3.10).
- Creates a `imageflow` user and puts everything in `/srv/imageflow` (code, database, uploads, exports).
- Writes the settings file `/srv/imageflow/app/.env` with a new secret key and your IP.
- Starts two services: `imageflow-web` (the site) and `imageflow-worker` (renders exports).
- Adds an nginx site that answers only to your server's IP, switches off only the site you chose, and reloads nginx
  without restarting it, so other sites stay online. It opens port 80 in `ufw` if that is on, and adds a nightly
  cleanup of old exports.
- Runs a self-check at the end. All lines should say PASS.

### Updating later

Upload and unzip the new version, then run `sudo bash deploy/install_ubuntu.sh` again. Your database, uploads and
secret key are kept.

### Sharing the server with other sites

- nginx is only reloaded, never restarted, and other sites' config files are not changed.
- Image Flow uses Redis database 1 with its own key prefix. If Redis is already running for another app, it is not
  restarted. If that Redis has a password, put it in `/srv/imageflow/app/.env` as `REDIS_URL=redis://:PASSWORD@127.0.0.1:6379/1`
  and restart the two services.
- The web app and the export renderer use internal ports 8010 and 8081. If something else uses them, the installer says
  so. Run it again with other ports:
  `sudo env IMAGEFLOW_WEB_PORT=8110 IMAGEFLOW_RENDER_PORT=8181 bash deploy/install_ubuntu.sh`
- A WordPress site, PHP and MySQL already use memory. Exports need about 500 MB more while they render, so use at least a
  2 GB droplet, or accept the swap file.

### Going back to the old site

```bash
sudo rm /etc/nginx/sites-enabled/imageflow
sudo mv /root/old-nginx-sites-*/* /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
# and start the old service again, for example:  sudo systemctl enable --now gunicorn
```

### Beta notes

- The site uses plain http, so passwords and uploads travel unencrypted. Use a password for the admin login that you
  do not use anywhere else. Admin pages are `/studio/admin/` and `/admin/`.
- To add a domain and https later: point the domain at the droplet, put it in `server_name` in
  `/etc/nginx/sites-available/imageflow`, run `sudo apt install certbot python3-certbot-nginx && sudo certbot --nginx -d example.com`,
  then in `/srv/imageflow/app/.env` set `DJANGO_ALLOWED_HOSTS=example.com,127.0.0.1`,
  `DJANGO_CSRF_TRUSTED_ORIGINS=https://example.com` and `IMAGEFLOW_SECURE_COOKIES=1`, and run
  `sudo systemctl restart imageflow-web imageflow-worker`.

### Handy commands

```bash
sudo -u imageflow /srv/imageflow/manage.sh check_export      # is this server ready to export?
sudo -u imageflow /srv/imageflow/manage.sh createsuperuser   # another admin login
journalctl -u imageflow-web -f                               # website logs
journalctl -u imageflow-worker -f                            # export logs
sudo systemctl restart imageflow-web imageflow-worker        # restart
```

`http://YOUR_IP/healthz/` shows a short report. `"export_ready": true` means Chromium, FFmpeg, Redis and a worker are
all in place.

---

## Troubleshooting

| What you see | Cause and fix |
|---|---|
| "The export service is not running right now" | The worker is stopped. `sudo systemctl start imageflow-worker` |
| "Chromium is not installed on the server" | `sudo PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright /srv/imageflow/venv/bin/playwright install --with-deps chromium`, then restart the worker |
| "The render page could not be opened (HTTP 400)" | The worker's address is missing from `DJANGO_ALLOWED_HOSTS`. Keep `127.0.0.1` in the list |
| "The render page could not be opened (HTTP 404)" or connection error | nginx's internal port (8081 by default) is not running. Run `sudo nginx -t && sudo systemctl reload nginx` |
| Upload or export fails with "session expired" | `DJANGO_CSRF_TRUSTED_ORIGINS` does not match the address in your browser (it must be `http://YOUR_IP`) |
| The page does not open from your computer | Allow port 80 in the DigitalOcean Cloud Firewall and in `ufw` |
| Server crashes during export | Not enough memory. Add swap (the installer offers it) or use a bigger droplet |
| `502 Bad Gateway` | The site is still starting, or stopped. `journalctl -u imageflow-web -n 50` |
| Another site answers at your IP instead of Image Flow | That site's nginx config also lists your IP in `server_name`. Run the installer again and pick it to be replaced |

---

## Other ways to run it

**Docker** (`Dockerfile`, `docker-compose.yml`, `deploy/Caddyfile`, `.env.example`): Compose starts the web app, an export
worker, Redis and Caddy for automatic https. Install Docker, copy `.env.example` to `.env`, edit it, then
`docker compose up -d --build`. Use `DOMAIN=:80` for plain http on an IP. Run
`docker compose exec worker python manage.py check_export` afterwards. These files were written carefully but not run
here, so the Ubuntu installer above is the tested route.

**Manual setup without the script:** the pieces are in `deploy/`: `imageflow-web.service`, `imageflow-worker.service`
and `nginx.conf`. They expect the layout the installer creates in `/srv/imageflow`.

---

## Settings

All of these are environment variables, set in `/srv/imageflow/app/.env`.

| Variable | Default | Meaning |
|---|---|---|
| `DJANGO_DEBUG` | `1` | Set `0` on a server |
| `DJANGO_SECRET_KEY` | dev key | Required when debug is off |
| `DJANGO_ALLOWED_HOSTS` | `*` in debug | Hosts the site answers to |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | none | For example `http://203.0.113.7` |
| `IMAGEFLOW_DATA_DIR` | project folder | Database, uploads and exports |
| `REDIS_URL` | `redis://127.0.0.1:6379/1` | Redis location |
| `IMAGEFLOW_EXPORT_BACKEND` | `auto` | `rq` (separate worker) when debug is off, `thread` when on |
| `IMAGEFLOW_RENDER_BASE_URL` | empty | Address the worker uses to open the site |
| `IMAGEFLOW_CHROMIUM_NO_SANDBOX` | `0` (`1` in Docker) | Needed inside containers |
| `IMAGEFLOW_BEHIND_PROXY` | `0` | `1` when nginx or Caddy is in front |
| `IMAGEFLOW_SECURE_COOKIES` | `0` | `1` once the site uses https |
| `IMAGEFLOW_EXPORT_LIMIT_PER_HOUR` | `10` | Exports per visitor per hour |
| `IMAGEFLOW_EXPORT_QUEUE_MAX` | `20` | Longest waiting line before new exports are refused |
| `IMAGEFLOW_MAX_UPLOAD_MB` | `25` | Largest single image |
| `IMAGEFLOW_KEEP_EXPORTS_DAYS` / `IMAGEFLOW_KEEP_UPLOADS_DAYS` | `2` / `30` | How long files are kept |
