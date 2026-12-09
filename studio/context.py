"""Template context shared by every page."""
from pathlib import Path

from django.conf import settings

BRAND = "Image Flow"
_STATIC = Path(__file__).resolve().parent / "static"


def _version(rel):
    try:
        return int((_STATIC / rel).stat().st_mtime)
    except OSError:
        return 0


def brand(request):
    return {
        "brand": BRAND,
        "v_css": _version("css/style.css"),
        "v_scene": _version("js/scene.js"),
        "v_studio": _version("js/studio.js"),
        "v_landing": _version("js/landing.js"),
    }
