import hmac
import json
import os
import secrets
import time
import uuid
from functools import wraps

from django.conf import settings
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from PIL import Image, ImageOps

from . import catalog, content
from .models import MediaAsset, PlaceholderImage, TemplateConfig
from .services import health, queue as export_queue, render_service, store
from .services.project import ProjectError, sanitize_project

Image.MAX_IMAGE_PIXELS = 120_000_000


def staff_only(view):
    """Admin dashboard and its API are for signed-in staff only (log in at /admin/)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not (user.is_authenticated and user.is_staff):
            if request.path.startswith("/api/"):
                return JsonResponse({"error": "Staff login required."}, status=403)
            return redirect(f"/admin/login/?next={request.path}")
        return view(request, *args, **kwargs)
    return wrapper


def _client_ip(request):
    """The visitor's address. Behind a trusted proxy that is the first X-Forwarded-For entry."""
    if getattr(settings, "IMAGEFLOW_BEHIND_PROXY", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _export_backend():
    backend = getattr(settings, "IMAGEFLOW_EXPORT_BACKEND", "auto")
    if backend == "auto":
        return "thread" if settings.DEBUG else "rq"
    return backend


# --- pages -------------------------------------------------------------------

def _review_rows(reviews):
    """Split reviews into two rows for the drifting review wall."""
    middle = (len(reviews) + 1) // 2
    return [reviews[:middle], reviews[middle:] or reviews[:middle]]


def landing(request):
    config = store.get_config()
    by_id = {t["id"]: t for t in config["templates"]}
    bento = []
    for cell in content.BENTO:
        template = by_id.get(cell["id"])
        if template is None:
            continue
        bento.append({
            "id": template["id"], "name": template["name"], "description": template["description"],
            "w": cell["w"], "h": cell["h"], "span": f"s-{cell['w']}x{cell['h']}",
            "options": json.dumps(cell.get("options", {})),
            "bg": cell.get("bg", "#FFFFFF"),
        })
    return render(request, "studio/landing.html", {
        "title": "Image Flow | Turn your images into looping motion",
        "config": config,
        "bento": bento,
        "hero_options": json.dumps(content.HERO["options"]),
        "hero_template": content.HERO["template"],
        "hero_bg": content.HERO.get("bg", "#FFFFFF"),
        "review_rows": _review_rows(content.REVIEWS),
        "copies": range(4),
        "faq": content.FAQ,
        "reviews": content.REVIEWS,
        "social": content.SOCIAL_PROOF,
    })


@ensure_csrf_cookie
def studio(request):
    return render(request, "studio/studio.html", {
        "title": "Studio | Image Flow",
        "config": store.get_config(),
        "max_images": settings.IMAGEFLOW_MAX_IMAGES,
        "max_upload_mb": settings.IMAGEFLOW_MAX_UPLOAD_MB,
    })


@require_GET
def render_page(request, job_id):
    """Clean, UI-free stage that headless Chromium opens to capture export frames.
    It needs the secret token that was created with the export job."""
    project = store.get_project(job_id)
    token = request.GET.get("t", "")
    if project is None or not token or not hmac.compare_digest(token, project.get("_token", "")):
        raise Http404
    public = {k: v for k, v in project.items() if not k.startswith("_")}
    return render(request, "studio/render.html", {"project": public, "config": store.get_config()})


@require_GET
def healthz(request):
    report = health.check()
    return JsonResponse(report, status=200 if report["ok"] else 503)


# --- studio API --------------------------------------------------------------

@require_GET
def api_config(request):
    return JsonResponse(store.get_config())


@require_POST
def api_upload(request):
    """Accept images, check them, shrink to 2000px and store as WebP."""
    if not store.allow(f"upload:{_client_ip(request)}", settings.IMAGEFLOW_UPLOAD_LIMIT_PER_MINUTE, 60):
        return JsonResponse({"error": "Too many uploads. Please wait a minute."}, status=429)

    files = request.FILES.getlist("files")[:20]
    if not files:
        return JsonResponse({"error": "No images were sent."}, status=400)

    limit = settings.IMAGEFLOW_MAX_UPLOAD_MB * 1024 * 1024
    out_dir = os.path.join(settings.MEDIA_ROOT, "uploads")
    os.makedirs(out_dir, exist_ok=True)

    assets, errors = [], []
    for f in files:
        if f.size > limit:
            errors.append({"name": f.name, "error": f"Larger than {settings.IMAGEFLOW_MAX_UPLOAD_MB} MB."})
            continue
        try:
            with Image.open(f) as im:
                im = ImageOps.exif_transpose(im)
                has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
                im = im.convert("RGBA" if has_alpha else "RGB")
                im.thumbnail((2000, 2000))
                asset_id = f"m_{uuid.uuid4().hex[:10]}"
                rel = f"uploads/{asset_id}.webp"
                im.save(os.path.join(settings.MEDIA_ROOT, rel), "WEBP", quality=88)
                width, height = im.size
        except Exception:
            errors.append({"name": f.name, "error": "This file is not a supported image."})
            continue

        asset = MediaAsset.objects.create(
            id=asset_id, name=f.name[:255], kind="image", file=rel,
            width=width, height=height, aspect=round(width / height, 4) if height else 1.0,
        )
        assets.append({"id": asset.id, "name": asset.name, "url": asset.file.url,
                       "width": width, "height": height})

    status = 200 if assets else 400
    return JsonResponse({"assets": assets, "errors": errors}, status=status)


@require_POST
def api_export_start(request):
    try:
        body = json.loads(request.body.decode("utf-8"))
        project = sanitize_project(body.get("project"))
    except (ValueError, ProjectError) as exc:
        return JsonResponse({"error": str(exc) or "Invalid project."}, status=400)

    fmt = body.get("format") if body.get("format") in {"mp4", "gif"} else "mp4"
    size = body.get("size") if body.get("size") in {480, 720, 1080} else 720
    fps = body.get("fps") if body.get("fps") in {12, 24, 30} else 24
    if fmt == "gif":
        fps = min(fps, 20) if fps != 12 else 12
    title = str(body.get("title") or "")[:60]

    if not store.allow(f"export:{_client_ip(request)}", settings.IMAGEFLOW_EXPORT_LIMIT_PER_HOUR, 3600):
        return JsonResponse({"error": "Export limit reached. Please try again later."}, status=429)

    backend = _export_backend()
    base = settings.IMAGEFLOW_RENDER_BASE_URL
    if backend == "rq":
        if not base:
            return JsonResponse({"error": "The export service is not set up yet (IMAGEFLOW_RENDER_BASE_URL)."}, status=503)
        try:
            if export_queue.worker_count() == 0:
                return JsonResponse({"error": "The export service is not running right now. Please try again later."}, status=503)
            if export_queue.queue_length() >= settings.IMAGEFLOW_EXPORT_QUEUE_MAX:
                return JsonResponse({"error": "Many exports are waiting right now. Please try again in a few minutes."}, status=429)
        except Exception:
            return JsonResponse({"error": "The export service is unavailable. Please try again soon."}, status=503)
    else:
        base = base or f"{request.scheme}://127.0.0.1:{request.get_port()}"
        if not store.acquire_render_slot():
            return JsonResponse({"error": "The renderer is busy. Please try again in a minute."}, status=429)

    job_id = uuid.uuid4().hex[:12]
    project["_token"] = secrets.token_urlsafe(24)
    store.save_project(job_id, project)
    store.save_job(job_id, status="queued", progress=0, message="Waiting to start", format=fmt)

    if backend == "rq":
        try:
            export_queue.enqueue_export(job_id, base.rstrip("/"), fmt, size, fps, title)
        except Exception:
            store.save_job(job_id, status="error", message="The export service is unavailable. Please try again soon.")
            return JsonResponse({"error": "The export service is unavailable. Please try again soon."}, status=503)
    else:
        render_service.start_export(job_id, base.rstrip("/"), fmt, size, fps, title)
    return JsonResponse({"id": job_id})


@require_GET
def api_export_status(request, job_id):
    job = store.get_job(job_id)
    if job is None:
        return JsonResponse({"error": "Export not found."}, status=404)
    if job.get("status") == "rendering" and time.time() - job.get("updated", time.time()) > store.STALE_AFTER_SECONDS:
        job = store.save_job(job_id, status="error", message="The export stopped unexpectedly. Please try again.")
    return JsonResponse({k: v for k, v in job.items() if not k.startswith("_")})


# --- admin dashboard (template tweaks and sample images) ---------------------

@staff_only
@ensure_csrf_cookie
def studio_admin_dashboard(request):
    raw_cats = TemplateConfig.objects.values_list("category", flat=True)
    return render(request, "studio/admin_dashboard.html", {
        "title": "Image Flow Admin",
        "config": store.get_config(),
        "templates_count": TemplateConfig.objects.count(),
        "placeholders_count": PlaceholderImage.objects.count(),
        "categories": sorted({c.strip().lower() for c in raw_cats if c}),
    })


@staff_only
def api_admin_templates(request):
    q = request.GET.get("q", "").strip().lower()
    cat = request.GET.get("category", "").strip().lower()
    queryset = TemplateConfig.objects.all()
    if cat and cat != "all":
        queryset = queryset.filter(category__iexact=cat)
    if q:
        queryset = queryset.filter(name__icontains=q) | queryset.filter(id__icontains=q) | queryset.filter(description__icontains=q)
    data = [{
        "id": t.id, "name": t.name, "category": t.category, "slots": t.slots, "loop": t.loop,
        "card_ratio": t.card_ratio, "is_pro": False, "is_new": t.is_new, "thumb_url": t.thumb_url,
        "description": t.description, "options": t.options or {},
        "updated_at": t.updated_at.strftime("%Y-%m-%d %H:%M"),
    } for t in queryset]
    raw_cats = TemplateConfig.objects.values_list("category", flat=True)
    return JsonResponse({"status": "ok", "templates": data, "total": len(data),
                         "categories": sorted({c.strip().lower() for c in raw_cats if c})})


@staff_only
def api_admin_template_detail(request, template_id):
    try:
        t = TemplateConfig.objects.get(id=template_id)
    except TemplateConfig.DoesNotExist:
        return JsonResponse({"error": f"Template '{template_id}' not found."}, status=404)

    if request.method == "GET":
        return JsonResponse({
            "id": t.id, "name": t.name, "category": t.category, "slots": t.slots, "loop": t.loop,
            "card_ratio": t.card_ratio, "is_pro": False, "is_new": t.is_new, "thumb_url": t.thumb_url,
            "description": t.description, "options": t.options or {},
        })

    if request.method == "POST":
        try:
            payload = json.loads(request.body.decode("utf-8"))
            if "name" in payload:
                t.name = str(payload["name"]).strip()
            if "category" in payload:
                t.category = str(payload["category"]).strip()
            if "loop" in payload:
                t.loop = float(payload["loop"])
            if "slots" in payload:
                t.slots = int(payload["slots"])
            if "description" in payload:
                t.description = str(payload["description"]).strip()
            if "options" in payload:
                known = {c["key"] for c in catalog.SCENES[catalog.TEMPLATES_BY_ID[t.id]["scene"]]}
                current = t.options or {}
                current.update({k: v for k, v in payload["options"].items() if k in known})
                t.options = current
            t.save()
            store.invalidate_config()
            return JsonResponse({"status": "ok", "message": f"Template '{t.name}' updated.",
                                 "template": {"id": t.id, "name": t.name, "options": t.options}})
        except Exception as exc:
            return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse({"error": "Method not allowed"}, status=405)


@staff_only
def api_admin_template_thumbnail(request, template_id):
    return JsonResponse({"error": "Image Flow shows live previews, so thumbnails are not used."}, status=410)


@staff_only
def api_admin_placeholders(request):
    rows = {p.slot_number: p for p in PlaceholderImage.objects.all()}
    data = []
    for sample in store.get_config()["samples"]:
        row = rows.get(sample["slot"])
        data.append({
            "slot_number": sample["slot"], "title": sample["title"], "url": sample["url"],
            "is_active": True,
            "updated_at": row.updated_at.strftime("%Y-%m-%d %H:%M") if row else "",
        })
    return JsonResponse({"status": "ok", "placeholders": data, "total": len(data)})


@staff_only
def api_admin_placeholder_upload(request, slot_number):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    if "image" not in request.FILES:
        return JsonResponse({"error": "No image file provided."}, status=400)
    try:
        slot = int(slot_number)
        im = ImageOps.exif_transpose(Image.open(request.FILES["image"]))
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA" if has_alpha else "RGB")
        im.thumbnail((1600, 1600))

        filename = f"sample-{slot:02d}.webp"
        target_dir = os.path.join(os.path.dirname(__file__), "static", "studio", "placeholders")
        os.makedirs(target_dir, exist_ok=True)
        im.save(os.path.join(target_dir, filename), "WEBP", quality=85)

        url = f"{settings.STATIC_URL}studio/placeholders/{filename}?v={uuid.uuid4().hex[:6]}"
        row, _ = PlaceholderImage.objects.get_or_create(slot_number=slot)
        title = request.POST.get("title", "").strip()
        if title:
            row.title = title
        row.custom_url = url
        row.is_active = True
        row.save()
        store.invalidate_config()
        return JsonResponse({"status": "ok", "slot_number": slot, "url": url, "title": row.title,
                             "message": f"Sample {slot:02d} replaced."})
    except Exception as exc:
        return JsonResponse({"error": str(exc)}, status=500)


@staff_only
def api_admin_placeholder_reset(request, slot_number):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    slot = int(slot_number)
    url = f"{settings.STATIC_URL}studio/placeholders/sample-{slot:02d}.webp"
    row, _ = PlaceholderImage.objects.get_or_create(slot_number=slot)
    row.custom_url = url
    row.title = f"Sample {slot:02d}"
    row.save()
    store.invalidate_config()
    return JsonResponse({"status": "ok", "slot_number": slot, "url": url, "message": f"Sample {slot:02d} reset."})
