"""
Image Flow template catalog.

Every template points at a "scene" (the CSS/JS recipe in static/js/scene.js) and
lists the controls shown in the studio's Tweak step. The studio builds its panel
from this data, so adding a control here is all it takes to show a new slider.

Control types:
  range   -> slider      (min, max, step, unit)
  choice  -> segmented   (options: [{value, label}])
  toggle  -> on/off switch
"""

CATALOG_VERSION = 1

FRAMES = [
    {"id": "1:1", "label": "Square", "ratio": "1:1"},
    {"id": "16:9", "label": "Wide", "ratio": "16:9"},
    {"id": "9:16", "label": "Tall", "ratio": "9:16"},
    {"id": "4:5", "label": "Portrait", "ratio": "4:5"},
]

LOOPS = [8, 12, 16, 24]

BACKGROUNDS = [
    {"id": "#2B2D42", "label": "Slate"},
    {"id": "#EDF2F4", "label": "Off-white"},
    {"id": "#EF233C", "label": "Crimson"},
    {"id": "#FFFFFF", "label": "White"},
    {"id": "#000000", "label": "Black"},
]

CATEGORIES = ["3D", "Flow", "Scroll", "Grid"]


def rng(key, label, lo, hi, default, group, step=1, unit="", hint=""):
    return {"key": key, "type": "range", "label": label, "min": lo, "max": hi,
            "step": step, "unit": unit, "default": default, "group": group, "hint": hint}


def choice(key, label, options, default, group, hint=""):
    return {"key": key, "type": "choice", "label": label, "default": default, "group": group,
            "hint": hint, "options": [{"value": v, "label": l} for v, l in options]}


def toggle(key, label, default, group, hint=""):
    return {"key": key, "type": "toggle", "label": label, "default": default, "group": group, "hint": hint}


DIRECTION = [(1, "Clockwise"), (-1, "Counter")]
DIRECTION_LR = [(1, "Left"), (-1, "Right")]
DIRECTION_FB = [(1, "Forward"), (-1, "Backward")]
RATIOS = [(1, "Square"), (1.25, "4:5"), (1.5, "2:3"), (0.75, "4:3"), (0.5625, "16:9")]

# Shared "Style" controls, appended to every scene.
def style_controls(radius=4, shadow=40, perspective=None):
    items = [
        rng("radius", "Corner radius", 0, 40, radius, "Style", hint="Rounds the corners of every image."),
        rng("shadow", "Shadow", 0, 100, shadow, "Style", hint="Soft shadow under each image."),
    ]
    if perspective:
        lo, hi, default = perspective
        items.insert(0, rng("perspective", "Depth", lo, hi, default, "Style",
                            hint="Lower values look more dramatic. Higher values look flatter."))
    return items


SCENES = {
    "ring": [
        rng("cards", "Images in ring", 6, 24, 12, "Layout"),
        rng("size", "Image size", 10, 40, 20, "Layout"),
        rng("gap", "Spacing", 0, 80, 12, "Layout", unit="%"),
        rng("tilt", "Tilt", -60, 60, -18, "Layout", unit="°"),
        rng("rise", "Spiral rise", 0, 8, 0, "Layout", hint="Raises each image a little higher than the last."),
        choice("direction", "Spin", DIRECTION, 1, "Motion"),
        rng("fade", "Back fade", 0, 100, 70, "Style", unit="%", hint="Dims images on the far side of the ring."),
        *style_controls(perspective=(60, 260, 160)),
    ],
    "globe": [
        rng("cards", "Images on globe", 12, 48, 28, "Layout"),
        rng("size", "Image size", 6, 20, 12, "Layout"),
        rng("globe", "Globe size", 20, 60, 34, "Layout"),
        rng("tilt", "Tilt", -50, 50, -14, "Layout", unit="°"),
        choice("direction", "Spin", DIRECTION, 1, "Motion"),
        rng("fade", "Back fade", 0, 100, 60, "Style", unit="%"),
        *style_controls(shadow=30, perspective=(60, 260, 140)),
    ],
    "tunnel": [
        rng("cards", "Images in tunnel", 6, 24, 14, "Layout"),
        rng("size", "Image size", 12, 40, 22, "Layout"),
        rng("spread", "Tunnel width", 10, 60, 30, "Layout"),
        rng("depth", "Tunnel length", 60, 400, 220, "Layout"),
        rng("sway", "Sway", 0, 60, 18, "Motion", unit="°", hint="Gently rocks the tunnel side to side."),
        *style_controls(perspective=(40, 200, 100)),
    ],
    "cascade": [
        rng("cards", "Images in stack", 5, 16, 9, "Layout"),
        rng("size", "Image size", 20, 60, 38, "Layout"),
        rng("distance", "Travel distance", 20, 100, 56, "Layout"),
        rng("angle", "Path angle", -90, 90, -30, "Layout", step=5, unit="°"),
        choice("direction", "Flow", DIRECTION_FB, 1, "Motion"),
        rng("cardTilt", "Image tilt", -45, 45, -16, "Style", unit="°"),
        *style_controls(shadow=55, perspective=(40, 200, 90)),
    ],
    "coverflow": [
        rng("cards", "Images in row", 5, 15, 9, "Layout"),
        rng("size", "Image size", 20, 50, 32, "Layout"),
        rng("spacing", "Spacing", 8, 40, 20, "Layout"),
        rng("sideAngle", "Side angle", 0, 80, 52, "Layout", unit="°"),
        rng("sideDepth", "Side depth", 0, 60, 26, "Layout"),
        choice("direction", "Moves", DIRECTION_LR, 1, "Motion"),
        *style_controls(shadow=50, perspective=(40, 200, 100)),
    ],
    "drift": [
        rng("columns", "Columns", 2, 6, 4, "Layout"),
        rng("gap", "Spacing", 0, 8, 2, "Layout"),
        choice("ratio", "Image shape", RATIOS, 1.25, "Layout"),
        rng("speed", "Speed", 1, 4, 1, "Motion", unit="×", hint="How many times the columns travel in one loop."),
        toggle("alternate", "Alternate directions", True, "Motion"),
        rng("tilt", "Tilt", 0, 70, 38, "Style", unit="°"),
        rng("rotate", "Rotate", -45, 45, -14, "Style", unit="°"),
        *style_controls(shadow=35, perspective=(60, 260, 130)),
    ],
    "marquee": [
        rng("rows", "Rows", 2, 5, 3, "Layout"),
        rng("gap", "Spacing", 0, 8, 2, "Layout"),
        choice("ratio", "Image shape", RATIOS, 0.75, "Layout"),
        rng("speed", "Speed", 1, 4, 1, "Motion", unit="×"),
        toggle("alternate", "Alternate directions", True, "Motion"),
        rng("tilt", "Tilt", 0, 60, 0, "Style", unit="°"),
        rng("rotate", "Rotate", -30, 30, -8, "Style", unit="°"),
        *style_controls(shadow=35, perspective=(60, 260, 130)),
    ],
    "grid": [
        rng("columns", "Columns", 2, 6, 4, "Layout"),
        rng("rows", "Rows", 2, 6, 4, "Layout"),
        rng("gap", "Spacing", 0, 8, 2, "Layout"),
        choice("ratio", "Image shape", RATIOS, 1, "Layout"),
        choice("effect", "Effect", [("pop", "Pop"), ("flip", "Flip"), ("lift", "Lift")], "pop", "Motion"),
        rng("wave", "Wave", 0, 100, 55, "Motion", unit="%", hint="How far apart the images move from each other."),
        rng("tilt", "Tilt", 0, 60, 24, "Style", unit="°"),
        rng("rotate", "Rotate", -45, 45, -8, "Style", unit="°"),
        *style_controls(shadow=35, perspective=(60, 260, 140)),
    ],
}


def _defaults(scene):
    return {c["key"]: c["default"] for c in SCENES[scene]}


def _template(tid, scene, name, category, description, loop=16, overrides=None):
    options = _defaults(scene)
    options.update(overrides or {})
    return {
        "id": tid,
        "scene": scene,
        "name": name,
        "category": category,
        "description": description,
        "loop": loop,
        "options": options,
    }


TEMPLATES = [
    _template("orbit-ring", "ring", "Orbit Ring", "3D",
              "Images circle around you in a smooth ring."),
    _template("helix", "ring", "Helix", "3D",
              "A rising spiral of images that turns slowly.",
              overrides={"cards": 14, "rise": 5, "tilt": -6, "size": 16, "gap": 20}),
    _template("globe", "globe", "Globe", "3D",
              "Images wrap a sphere that spins in place.", loop=24),
    _template("fly-through", "tunnel", "Fly Through", "3D",
              "Fly forward through a tunnel of images."),
    _template("cascade", "cascade", "Cascade", "Flow",
              "Images glide past one after another."),
    _template("coverflow", "coverflow", "Coverflow", "Flow",
              "A classic flowing row with the focus in the middle."),
    _template("column-drift", "drift", "Column Drift", "Scroll",
              "Tilted columns that drift up and down."),
    _template("row-marquee", "marquee", "Row Marquee", "Scroll",
              "Rows of images sliding past, left and right."),
    _template("pop-grid", "grid", "Pop Grid", "Grid",
              "A tidy grid that ripples with motion."),
]

TEMPLATES_BY_ID = {t["id"]: t for t in TEMPLATES}
DEFAULT_TEMPLATE = "orbit-ring"
