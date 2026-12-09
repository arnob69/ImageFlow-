"""Server readiness report used by /healthz/ and the check_export command."""
import os
import shutil
import time

import redis
from django.conf import settings
from django.db import connection

_cache = {}


def _cached(name, ttl, fn):
    now = time.monotonic()
    hit = _cache.get(name)
    if hit and now - hit[0] < ttl:
        return hit[1]
    value = fn()
    _cache[name] = (now, value)
    return value


def chromium_ready():
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return os.path.exists(p.chromium.executable_path)
    except Exception:
        return False


def ffmpeg_ready():
    return shutil.which("ffmpeg") is not None


def check():
    report = {"db": False, "redis": False}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        report["db"] = True
    except Exception:
        pass

    redis_client = None
    try:
        redis_client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
        redis_client.ping()
        report["redis"] = True
    except Exception:
        pass

    from ..views import _export_backend

    backend = _export_backend()
    report["export_backend"] = backend
    report["ffmpeg"] = _cached("ffmpeg", 60, ffmpeg_ready)
    report["chromium"] = _cached("chromium", 60, chromium_ready)

    export_ready = report["ffmpeg"] and report["chromium"]
    if backend == "rq":
        report["render_url_set"] = bool(settings.IMAGEFLOW_RENDER_BASE_URL)
        export_ready = export_ready and report["render_url_set"] and report["redis"]
        try:
            from . import queue as export_queue

            report["queued"] = export_queue.queue_length()
            report["workers"] = export_queue.worker_count()
            export_ready = export_ready and report["workers"] > 0
        except Exception:
            report["workers"] = 0
            export_ready = False
    report["export_ready"] = bool(export_ready)
    report["ok"] = report["db"] and report["redis"]
    return report
