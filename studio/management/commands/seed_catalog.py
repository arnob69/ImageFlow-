from django.core.management.base import BaseCommand

from studio import catalog
from studio.models import TemplateConfig
from studio.services.store import invalidate_config


class Command(BaseCommand):
    help = "Load the Image Flow templates into the database so the admin dashboard can tweak them."

    def add_arguments(self, parser):
        parser.add_argument("--prune", action="store_true",
                            help="Delete template rows that are not part of the Image Flow catalog.")

    def handle(self, *args, **options):
        keep = []
        for t in catalog.TEMPLATES:
            TemplateConfig.objects.update_or_create(
                id=t["id"],
                defaults={
                    "name": t["name"],
                    "category": t["category"],
                    "slots": t["options"].get("cards", 12),
                    "loop": float(t["loop"]),
                    "card_ratio": "1:1",
                    "description": t["description"],
                    "options": t["options"],
                },
            )
            keep.append(t["id"])
        if options["prune"]:
            removed, _ = TemplateConfig.objects.exclude(id__in=keep).delete()
            self.stdout.write(f"Removed {removed} old template rows.")
        invalidate_config()
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(keep)} templates."))
