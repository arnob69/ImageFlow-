"""
Copy for the landing page.

REVIEWS and SOCIAL_PROOF are SAMPLE TEXT written as placeholders. Replace them with
real quotes and numbers from your own users before you launch.
"""

SOCIAL_PROOF = {
    "line": "Loved by designers, developers and creators",
    "initials": ["M", "D", "S", "A"],
}

REVIEWS = [
    {"quote": "I dropped in twelve screenshots and had a clean looping reel in about five minutes. The tweak panel makes it easy to get the look I want.",
     "name": "Maya R.", "role": "Product designer"},
    {"quote": "The Orbit Ring is exactly what my portfolio needed. Exporting a GIF for my case study took one click.",
     "name": "Daniel K.", "role": "Freelance developer"},
    {"quote": "No sign-up, no clutter. I open it, add my images and I am done.",
     "name": "Sofia L.", "role": "Content creator"},
    {"quote": "The loops are seamless, which is what I care about most for social posts. I never see a jump when it restarts.",
     "name": "Arjun P.", "role": "Social media manager"},
    {"quote": "Finally a motion tool that does not feel like learning new software. The sliders just make sense.",
     "name": "Lena W.", "role": "Brand designer"},
    {"quote": "I use Column Drift for every app launch teaser now.",
     "name": "Tom H.", "role": "Indie app maker"},
]

FAQ = [
    {"q": "What is Image Flow?",
     "a": "Image Flow turns your pictures into smooth, looping motion. You add images, pick a template, tweak it with simple sliders, and export a video or GIF."},
    {"q": "Do I need an account?",
     "a": "No. Open the studio and start. Your project is remembered in this browser, so you can come back to it."},
    {"q": "Which image types can I use?",
     "a": "JPG, PNG and WebP work well. Very large pictures are shrunk to fit, so they stay quick to preview."},
    {"q": "What can I export?",
     "a": "MP4 video or GIF, in square, wide, tall or portrait shapes, at small, standard or HD quality."},
    {"q": "How long does an export take?",
     "a": "Most exports finish in under a minute. Longer loops and higher quality take a little more time. You can watch the progress while it renders."},
    {"q": "Will the loop jump when it restarts?",
     "a": "No. Every template is built to loop seamlessly, so the end of the video flows straight back into the start."},
    {"q": "What happens to the images I upload?",
     "a": "Uploaded images are saved on the server so they can be used when your video is rendered. Sample images are only there to help you try things out."},
]


# Hero live preview (16:9). Options override the template's defaults for this frame only.
HERO = {"template": "orbit-ring", "bg": "#FFFFFF", "options": {"size": 32, "tilt": -12, "gap": 12, "perspective": 200}}

# Bento layout for the template grid on a 4 column grid: id, width and height in cells.
BENTO = [
    {"id": "orbit-ring", "w": 2, "h": 2, "bg": "#FFFFFF", "options": {"size": 22}},
    {"id": "globe", "w": 1, "h": 1, "bg": "#EF233C", "options": {"size": 15, "globe": 40, "cards": 26}},
    {"id": "helix", "w": 1, "h": 1, "bg": "#FFFFFF", "options": {"size": 13, "rise": 3.2, "perspective": 170}},
    {"id": "fly-through", "w": 2, "h": 1, "bg": "#FFFFFF", "options": {"size": 30, "spread": 26, "depth": 180}},
    {"id": "column-drift", "w": 1, "h": 2, "bg": "#FFFFFF", "options": {"columns": 3}},
    {"id": "cascade", "w": 2, "h": 1, "bg": "#EF233C", "options": {"size": 50, "distance": 46, "angle": -12}},
    {"id": "pop-grid", "w": 1, "h": 2, "bg": "#FFFFFF", "options": {"columns": 3, "rows": 6}},
    {"id": "coverflow", "w": 2, "h": 1, "bg": "#FFFFFF", "options": {"size": 46, "spacing": 24}},
    {"id": "row-marquee", "w": 4, "h": 1, "bg": "#FFFFFF", "options": {"rows": 2}},
]
