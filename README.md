# Image Flow

Turn images into looping motion. Landing page at `/`, studio at `/studio/`.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium        # used by Export
# FFmpeg must be on your PATH (used by Export)

redis-server                       # or: docker run -p 6379:6379 redis
python manage.py migrate
python manage.py seed_catalog --prune
python manage.py createsuperuser   # for /studio/admin/
python manage.py runserver
```

Open http://127.0.0.1:8000/

Settings you can change with environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `REDIS_URL` | `redis://127.0.0.1:6379/1` | Redis location |
| `USE_REDIS` | `1` | Set `0` to use in-memory cache (no Redis, dev only) |
| `DJANGO_DEBUG` | `1` | Set `0` in production |
| `DJANGO_SECRET_KEY` | dev key | Set your own in production |
| `DJANGO_ALLOWED_HOSTS` | `*` in debug | Comma separated hosts |
| `IMAGEFLOW_RENDER_BASE_URL` | `http://127.0.0.1:<port>` | Only if behind a proxy on another port |

## What Redis does

- Caches the studio config (templates and sample images).
- Stores export progress, so the studio can show a progress bar.
- Rate limits uploads and exports, and caps how many exports render at once.
- Fronts sessions (`cached_db`).

**Redis on Windows:** Redis does not run natively on Windows. Use Docker (`docker run -p 6379:6379 redis`), WSL, or Memurai.

If Redis is unreachable, Image Flow logs a warning in the Django console and keeps working with in-memory storage, so uploads and exports still run while you develop. That fallback only lives inside one Python process, so run Redis in production.

## Where things are

```
studio/static/css/style.css      the only stylesheet (design system + all components)
studio/static/js/scene.js        builds each template's scene (motion is pure CSS)
studio/static/js/studio.js       studio UI
studio/static/js/landing.js      live previews on the landing page
studio/catalog.py                templates and their controls (add a control here and it appears in Tweak)
studio/content.py                landing page copy: FAQ, reviews, social proof, hero and bento layout
studio/templates/studio/         landing.html, studio.html, render.html, admin_dashboard.html
studio/cache.py                  Redis cache with the in-memory fallback
studio/services/render_service.py  export: headless Chromium frames + FFmpeg
studio/services/queue.py         Redis queue for exports (server mode)
Dockerfile, docker-compose.yml, deploy/   server setup (see DEPLOY.md); deploy/install_ubuntu.sh is the one-step installer
```

## Before you launch

`REVIEWS` and `SOCIAL_PROOF` in `studio/content.py` are sample text with made-up names. Replace them with real quotes and numbers.

## Notes

- No 3D library is used. Every template is CSS 3D transforms and keyframes. Add three.js only if you later need something CSS cannot do.
- Export steps every animation to an exact time and screenshots each frame, so loops are seamless. Locally it renders in a background thread. On a server it uses a Redis queue and separate worker processes (`python manage.py run_export_worker`). Visitors never install anything.
- Going live on a VPS? See `DEPLOY.md`. On Ubuntu, `sudo bash deploy/install_ubuntu.sh` sets everything up. `python manage.py check_export` and `/healthz/` tell you if the server can export.
- `/studio/admin/` and its API need a staff login (`/admin/`).
- In production serve `/media/` and `/exports/` from your web server (`DEPLOY.md` has Caddy and nginx configs). Django only serves them when `DEBUG` is on.
