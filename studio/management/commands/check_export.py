import subprocess
import sys

from django.conf import settings
from django.core.management.base import BaseCommand

from studio.services import health
from studio.services.render_service import chromium_launch_args, ffmpeg_path


class Command(BaseCommand):
    help = "Check that this machine can render exports (Chromium, FFmpeg, Redis)."

    def handle(self, *args, **options):
        failures = 0

        def report(ok, label, fix=""):
            nonlocal failures
            if ok:
                self.stdout.write(self.style.SUCCESS(f"PASS  {label}"))
            else:
                failures += 1
                self.stdout.write(self.style.ERROR(f"FAIL  {label}"))
                if fix:
                    self.stdout.write(f"      Fix: {fix}")

        # FFmpeg
        try:
            out = subprocess.run([ffmpeg_path(), "-version"], capture_output=True, text=True, timeout=20)
            report(out.returncode == 0, "FFmpeg runs", "Install FFmpeg and put it on the PATH (apt install ffmpeg).")
        except Exception:
            report(False, "FFmpeg runs", "Install FFmpeg and put it on the PATH (apt install ffmpeg).")

        # Chromium: really launch it and take a screenshot
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(args=chromium_launch_args())
                page = browser.new_page(viewport={"width": 320, "height": 180})
                page.set_content("<div style='width:100px;height:100px;transform:rotateY(30deg)'>ok</div>")
                shot = page.screenshot(type="jpeg")
                browser.close()
            report(len(shot) > 500, "Chromium launches and takes a screenshot")
        except ImportError:
            report(False, "Chromium launches", "pip install playwright")
        except Exception as exc:
            first = str(exc).strip().splitlines()[0] if str(exc).strip() else "unknown error"
            hint = "playwright install --with-deps chromium"
            if "sandbox" in str(exc).lower():
                hint = "set IMAGEFLOW_CHROMIUM_NO_SANDBOX=1 (needed inside Docker)"
            report(False, f"Chromium launches ({first[:90]})", hint)

        # Redis
        report_data = health.check()
        report(report_data["redis"], "Redis is reachable", f"Start Redis, or check REDIS_URL ({settings.REDIS_URL}).")
        report(report_data["db"], "Database works")

        backend = report_data["export_backend"]
        self.stdout.write(f"\nExport backend: {backend}")
        if backend == "rq":
            report(report_data.get("render_url_set", False), "IMAGEFLOW_RENDER_BASE_URL is set",
                   "Set it to a URL the worker can open, for example http://127.0.0.1:8081")
            workers = report_data.get("workers", 0)
            report(workers > 0, f"Export workers running ({workers})", "Start one: python manage.py run_export_worker")

        self.stdout.write("")
        if failures:
            self.stdout.write(self.style.ERROR(f"{failures} check(s) failed."))
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS("All checks passed. Exports are ready."))
