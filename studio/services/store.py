"""
Redis-backed helpers: the cached studio config, simple rate limits and the
export job records. Everything here goes through Django's cache so it works
with Redis (default) or the in-memory fallback.
"""
import copy
import glob
import logging
import os
import time

from django.core.cache import cache
from django.templatetags.static import static

from .. import catalog
from ..models import PlaceholderImage, TemplateConfig

logger = logging.getLogger(__name__)

CONFIG_KEY = f"config:v{catalog.CATALOG_VERSION}"
CONFIG_TTL = 60 * 60
JOB_TTL = 60 * 60 * 6
STALE_AFTER_SECONDS = 120
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")


# --- studio config -----------------------------------------------------------

def _sample_slots():
    pattern = os.path.join(STATIC_DIR, "studio", "placeholders", "sample-*.webp")
    slots = []
    for path in sorted(glob.glob(pattern)):
        name = os.path.basename(path)  # sample-07.webp
        try:
            slots.append(int(name[7:-5]))
        except ValueError:
            continue
    return slots


def _build_placeholders():
    try:
        rows = {p.slot_number: p for p in PlaceholderImage.objects.all()}
    except Exception:  # table not migrated yet
        rows = {}
    items = []
    for slot in _sample_slots():
        row = rows.get(slot)
        if row is not None and not row.is_active:
            continue
        url = static(f"studio/placeholders/sample-{slot:02d}.webp")
        title = f"Sample {slot:02d}"
        if row is not None:
            if row.image_file:
                url = row.image_file.url
            elif row.custom_url:
                url = row.custom_url
            if row.title:
                title = row.title
        items.append({"id": f"sample-{slot:02d}", "slot": slot, "title": title, "url": url})
    return items


def _build_templates():
    try:
        rows = {t.id: t for t in TemplateConfig.objects.all()}
    except Exception:
        rows = {}
    templates = []
    for base in catalog.TEMPLATES:
        item = copy.deepcopy(base)
        controls = catalog.SCENES[item["scene"]]
        known = {c["key"] for c in controls}
        row = rows.get(base["id"])
        if row is not None:
            item["name"] = row.name or item["name"]
            item["category"] = row.category or item["category"]
            item["description"] = row.description or item["description"]
            item["loop"] = row.loop or item["loop"]
            for key, value in (row.options or {}).items():
                if key in known:
                    item["options"][key] = value
        item["controls"] = controls
        templates.append(item)
    return templates


def build_config():
    return {
        "version": catalog.CATALOG_VERSION,
        "default_template": catalog.DEFAULT_TEMPLATE,
        "frames": catalog.FRAMES,
        "loops": catalog.LOOPS,
        "backgrounds": catalog.BACKGROUNDS,
        "categories": catalog.CATEGORIES,
        "templates": _build_templates(),
        "samples": _build_placeholders(),
    }


def get_config():
    try:
        config = cache.get(CONFIG_KEY)
    except Exception:  # Redis unreachable: still serve the pages, just uncached
        logger.warning("Redis is not reachable; building the studio config without cache.")
        return build_config()
    if config is None:
        config = build_config()
        try:
            cache.set(CONFIG_KEY, config, CONFIG_TTL)
        except Exception:
            pass
    return config


def invalidate_config():
    try:
        cache.delete(CONFIG_KEY)
    except Exception:
        pass


# --- rate limits -------------------------------------------------------------

def allow(bucket, limit, window_seconds):
    """Count a hit in `bucket`; return False once `limit` is passed inside the window."""
    key = f"rl:{bucket}"
    cache.add(key, 0, window_seconds)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, window_seconds)
        count = 1
    return count <= limit


# --- export jobs -------------------------------------------------------------

def job_key(job_id):
    return f"job:{job_id}"


def project_key(job_id):
    return f"jobproject:{job_id}"


def get_project(job_id):
    return cache.get(project_key(job_id))


def save_project(job_id, project):
    cache.set(project_key(job_id), project, JOB_TTL)


def get_job(job_id):
    return cache.get(job_key(job_id))


def save_job(job_id, **fields):
    job = cache.get(job_key(job_id)) or {"id": job_id}
    job.update(fields)
    job["updated"] = int(time.time())
    cache.set(job_key(job_id), job, JOB_TTL)
    return job


def acquire_render_slot(max_active=2):
    cache.add("export:active", 0, 60 * 30)
    try:
        active = cache.incr("export:active")
    except ValueError:
        cache.set("export:active", 1, 60 * 30)
        active = 1
    if active > max_active:
        release_render_slot()
        return False
    return True


def release_render_slot():
    try:
        if cache.decr("export:active") < 0:
            cache.set("export:active", 0, 60 * 30)
    except ValueError:
        pass
