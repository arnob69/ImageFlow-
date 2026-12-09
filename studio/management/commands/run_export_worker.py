from django.core.management.base import BaseCommand
from rq import Worker

from studio.services import queue as export_queue


class Command(BaseCommand):
    help = "Run an export worker. It takes export jobs from the Redis queue and renders them."

    def add_arguments(self, parser):
        parser.add_argument("--burst", action="store_true",
                            help="Stop when the queue is empty instead of waiting for more jobs.")

    def handle(self, *args, **options):
        self.stdout.write("Export worker started. Waiting for jobs...")
        worker = Worker([export_queue.get_queue()], connection=export_queue.connection())
        worker.work(burst=options["burst"])
