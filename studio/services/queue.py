"""Export queue on Redis (RQ). Web processes add jobs; worker processes render them."""
import redis
from django.conf import settings
from rq import Queue, Worker

QUEUE_NAME = "exports"
JOB_FUNCTION = "studio.services.render_service.run_export"


def connection():
    return redis.from_url(settings.REDIS_URL)


def get_queue():
    return Queue(QUEUE_NAME, connection=connection(), default_timeout=1800)


def enqueue_export(job_id, base_url, fmt, size, fps, title):
    return get_queue().enqueue(
        JOB_FUNCTION, job_id, base_url, fmt, size, fps, title,
        job_timeout=1800, result_ttl=0, failure_ttl=600,
    )


def queue_length():
    return get_queue().count


def worker_count():
    return Worker.count(queue=get_queue())
