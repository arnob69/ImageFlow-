import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from studio.models import MediaAsset


class Command(BaseCommand):
    help = "Delete old exports and old uploaded images so the server disk does not fill up."

    def add_arguments(self, parser):
        parser.add_argument("--exports-days", type=int, default=settings.IMAGEFLOW_KEEP_EXPORTS_DAYS)
        parser.add_argument("--uploads-days", type=int, default=settings.IMAGEFLOW_KEEP_UPLOADS_DAYS)

    def handle(self, *args, **options):
        now = time.time()
        removed_exports = 0
        exports = Path(settings.EXPORTS_ROOT)
        if exports.is_dir():
            cutoff = now - options["exports_days"] * 86400
            for f in exports.iterdir():
                if f.is_file() and f.stat().st_mtime < cutoff:
                    f.unlink()
                    removed_exports += 1

        removed_uploads = 0
        uploads = Path(settings.MEDIA_ROOT) / "uploads"
        if uploads.is_dir():
            cutoff = now - options["uploads_days"] * 86400
            for f in uploads.iterdir():
                if f.is_file() and f.stat().st_mtime < cutoff:
                    MediaAsset.objects.filter(file=f"uploads/{f.name}").delete()
                    f.unlink()
                    removed_uploads += 1

        self.stdout.write(f"Removed {removed_exports} old exports and {removed_uploads} old uploads.")
