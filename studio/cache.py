"""
Redis cache that keeps working when Redis is not running.

Image Flow uses Redis for the studio config, export progress and rate limits.
If the Redis server cannot be reached (for example on Windows, where Redis does
not run natively), this backend logs a warning and uses per-process memory
instead, so uploads and exports still work while you develop.

The fallback is only for development (IMAGEFLOW_REDIS_FALLBACK, on when DEBUG is
on). It lives inside one Python process, so on a server it is switched off and a
Redis problem raises an error instead of silently splitting state across workers.
"""
import logging
import time

from django.conf import settings
from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache

try:
    from redis.exceptions import RedisError
except ImportError:  # redis package missing: treat every failure as "down"
    RedisError = ()

logger = logging.getLogger(__name__)

RETRY_AFTER_SECONDS = 10

_METHODS = (
    "add", "get", "set", "touch", "delete", "get_many", "set_many",
    "delete_many", "has_key", "incr", "decr", "clear",
)


class ResilientRedisCache(RedisCache):
    def __init__(self, server, params):
        super().__init__(server, params)
        self._fallback = LocMemCache("imageflow-fallback", {"TIMEOUT": params.get("TIMEOUT", 300)})
        self._down_until = 0.0
        self._warned = False

    def _mark_down(self, exc):
        self._down_until = time.monotonic() + RETRY_AFTER_SECONDS
        if not self._warned:
            logger.warning(
                "Redis is not reachable (%s). Using in-memory storage instead. "
                "Start Redis to cache across restarts and processes.", exc.__class__.__name__
            )
            self._warned = True

    def _mark_up(self):
        if self._warned:
            logger.warning("Redis is reachable again.")
            self._warned = False


def _wrap(name):
    parent = getattr(RedisCache, name)

    def method(self, *args, **kwargs):
        if time.monotonic() >= self._down_until:
            try:
                result = parent(self, *args, **kwargs)
                self._mark_up()
                return result
            except ValueError:
                raise  # e.g. incr() on a missing key: a normal answer, not an outage
            except (RedisError, OSError) as exc:
                if not getattr(settings, "IMAGEFLOW_REDIS_FALLBACK", True):
                    raise
                self._mark_down(exc)
        return getattr(self._fallback, name)(*args, **kwargs)

    method.__name__ = name
    return method


for _name in _METHODS:
    setattr(ResilientRedisCache, _name, _wrap(_name))
