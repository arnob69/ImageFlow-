"""Validate a studio project before it is stored or rendered."""
import re

from .. import catalog

IMAGE_SRC = re.compile(r"^/(media/uploads|static/studio/placeholders)/[\w.\-]+(\?v=[0-9a-f]{1,12})?$")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class ProjectError(ValueError):
    pass


def sanitize_project(data):
    if not isinstance(data, dict):
        raise ProjectError("Project data is missing.")

    template = catalog.TEMPLATES_BY_ID.get(data.get("template"))
    if template is None:
        raise ProjectError("Unknown template.")

    incoming = data.get("options") if isinstance(data.get("options"), dict) else {}
    options = {}
    for control in catalog.SCENES[template["scene"]]:
        key = control["key"]
        value = incoming.get(key, template["options"].get(key, control["default"]))
        kind = control["type"]
        try:
            if kind == "range":
                value = float(value)
                value = max(control["min"], min(control["max"], value))
            elif kind == "choice":
                allowed = [o["value"] for o in control["options"]]
                value = next((a for a in allowed if float(a) == float(value)), control["default"])
            else:
                value = bool(value)
        except (TypeError, ValueError):
            value = control["default"]
        options[key] = value

    frame = data.get("frame")
    if frame not in {f["id"] for f in catalog.FRAMES}:
        frame = "1:1"

    try:
        loop = int(data.get("loop"))
    except (TypeError, ValueError):
        loop = template["loop"]
    if loop not in catalog.LOOPS:
        loop = template["loop"]

    bg = data.get("bg")
    if not isinstance(bg, str) or not COLOR.match(bg):
        bg = catalog.BACKGROUNDS[0]["id"]

    images = data.get("images")
    if not isinstance(images, list):
        raise ProjectError("Add at least one image.")
    images = [s for s in images if isinstance(s, str) and IMAGE_SRC.match(s)]
    if not images:
        raise ProjectError("Your images are still uploading. Try again in a moment.")

    return {
        "template": template["id"],
        "scene": template["scene"],
        "options": options,
        "frame": frame,
        "loop": loop,
        "bg": bg,
        "images": images[:40],
    }


def frame_size(frame, longest):
    """Pixel size for a frame id such as "16:9", longest side = `longest`, both even."""
    fw, fh = (int(n) for n in frame.split(":"))
    if fw >= fh:
        w, h = longest, longest * fh / fw
    else:
        w, h = longest * fw / fh, longest
    return int(round(w / 2) * 2), int(round(h / 2) * 2)
