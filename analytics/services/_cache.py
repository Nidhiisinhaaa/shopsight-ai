"""5-minute locmem caching for service functions, keyed by all arguments."""

import functools
import hashlib
import json

from django.core.cache import cache

CACHE_TTL = 300


def _key(name, args, kwargs):
    payload = json.dumps(
        {"fn": name, "args": args, "kwargs": kwargs},
        default=str,
        sort_keys=True,
    )
    return "svc:" + hashlib.md5(payload.encode()).hexdigest()


def cached(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        key = _key(fn.__name__, args, kwargs)
        hit = cache.get(key)
        if hit is not None:
            return hit
        result = fn(*args, **kwargs)
        cache.set(key, result, CACHE_TTL)
        return result

    return wrapper
