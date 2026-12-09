"""
Export renderer.

The studio scenes are pure CSS animations, so an export is deterministic: open
/render/<job>/ in headless Chromium, set every animation to an exact time, take
a screenshot, repeat for each frame, then let FFmpeg turn the frames into a
video. Progress is written to Redis so the studio can show a progress bar.

Everything here runs on the server. Visitors only need a normal web browser.
"""
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from django.conf import settings

from . import store
from .project import frame_size


def ffmpeg_path():
    return shutil.which("ffmpeg") or "ffmpeg"


def chromium_launch_args():
    args = ["--disable-dev-shm-usage"]
    root = hasattr(os, "geteuid") and os.geteuid() == 0
    if root or getattr(settings, "IMAGEFLOW_CHROMIUM_NO_SANDBOX", False):
        args.append("--no-sandbox")
    return args


def start_export(job_id, base_url, fmt, size, fps, title):
    """Render in a background thread of this process (development)."""
    thread = threading.Thread(
        target=run_export, args=(job_id, base_url, fmt, size, fps, title, True), daemon=True
    )
    thread.start()


def _slug(text):
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text or "").strip("-").lower()
    return (text or "image-flow")[:40]


def _encode(frames_dir, out_path, fmt, fps, width):
    ffmpeg = ffmpeg_path()
    pattern = str(frames_dir / "f%05d.jpg")
    if fmt == "gif":
        vf = (
            f"fps={fps},scale={min(width, 720)}:-1:flags=lanczos,split[a][b];"
            "[a]palettegen=max_colors=192[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
        )
        cmd = [ffmpeg, "-y", "-framerate", str(fps), "-i", pattern, "-vf", vf, "-loop", "0", str(out_path)]
    else:
        cmd = [
            ffmpeg, "-y", "-framerate", str(fps), "-i", pattern,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path),
        ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError("FFmpeg could not build the video: " + result.stderr[-300:])


def run_export(job_id, base_url, fmt, size, fps, title, release_slot=False):
    tmp = Path(tempfile.mkdtemp(prefix="imageflow_"))
    try:
        project = store.get_project(job_id)
        if project is None:
            store.save_job(job_id, status="error", message="This export expired. Please start it again.")
            return

        from playwright.sync_api import sync_playwright

        width, height = frame_size(project["frame"], size)
        total = int(project["loop"] * fps)
        store.save_job(job_id, status="rendering", progress=0, message="Preparing the stage")

        with sync_playwright() as p:
            browser = p.chromium.launch(args=chromium_launch_args())
            try:
                page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
                url = f"{base_url.rstrip('/')}/render/{job_id}/?t={project.get('_token', '')}"
                response = page.goto(url, wait_until="load")
                if response is None or response.status != 200:
                    code = response.status if response is not None else "no response"
                    raise RuntimeError(
                        f"The render page could not be opened (HTTP {code}). Check IMAGEFLOW_RENDER_BASE_URL "
                        "and DJANGO_ALLOWED_HOSTS.")
                page.wait_for_function("window.__ifReady === true", timeout=90000)
                for k in range(total):
                    page.evaluate("t => window.__ifSeek(t)", k * 1000.0 / fps)
                    page.screenshot(path=str(tmp / f"f{k:05d}.jpg"), type="jpeg", quality=92)
                    if k % 3 == 0 or k == total - 1:
                        pct = int(90 * (k + 1) / total)
                        store.save_job(job_id, status="rendering", progress=pct,
                                       message=f"Rendering frame {k + 1} of {total}")
            finally:
                browser.close()

        store.save_job(job_id, status="rendering", progress=92, message="Building your file")
        os.makedirs(settings.EXPORTS_ROOT, exist_ok=True)
        filename = f"imageflow-{_slug(title)}-{job_id[:6]}.{fmt}"
        out_path = Path(settings.EXPORTS_ROOT) / filename
        _encode(tmp, out_path, fmt, fps, width)

        store.save_job(
            job_id, status="done", progress=100, message="Ready",
            url=f"{settings.EXPORTS_URL}{filename}", filename=filename,
            size_mb=round(out_path.stat().st_size / (1024 * 1024), 2),
        )
    except ImportError:
        store.save_job(job_id, status="error", message=(
            "Playwright is not installed on the server. Run: pip install playwright, "
            "then: playwright install --with-deps chromium"))
    except FileNotFoundError:
        store.save_job(job_id, status="error", message=(
            "FFmpeg was not found on the server. Install FFmpeg and make sure it is on the PATH."))
    except Exception as exc:  # surface a short, readable message to the studio
        text = str(exc)
        if "playwright install" in text or "Executable doesn't exist" in text:
            text = "Chromium is not installed on the server. Run: playwright install --with-deps chromium"
        store.save_job(job_id, status="error", message=text[:300] or "The export failed.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if release_slot:
            store.release_render_slot()
