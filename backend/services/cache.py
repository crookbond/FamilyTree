"""
A small in-process cache for read-heavy family data (trees, the assistant's kin graph).

Every change made through the API bumps one version number (see the after_request hook in
api/routes.py), and anything cached under an older version is ignored. Entries also expire
after TTL seconds, which covers changes made outside the API (seed scripts, tools).
"""
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Hashable

TTL = 300
MAX_ENTRIES = 256

_lock = threading.Lock()
_version = 1
_entries: "OrderedDict[Hashable, tuple]" = OrderedDict()
stats = {'hits': 0, 'misses': 0, 'invalidations': 0}


def version() -> int:
    return _version


def invalidate() -> None:
    """Something changed: everything cached so far is stale."""
    global _version
    with _lock:
        _version += 1
        _entries.clear()
        stats['invalidations'] += 1


def get_or_build(key: Hashable, build: Callable[[], Any]) -> Any:
    now = time.time()
    with _lock:
        hit = _entries.get(key)
        if hit and hit[0] == _version and now - hit[1] < TTL:
            _entries.move_to_end(key)
            stats['hits'] += 1
            return hit[2]
        started_at = _version
    value = build()  # built outside the lock: slow queries don't block other readers
    with _lock:
        stats['misses'] += 1
        if _version == started_at:  # don't store something a write made stale meanwhile
            _entries[key] = (started_at, now, value)
            _entries.move_to_end(key)
            while len(_entries) > MAX_ENTRIES:
                _entries.popitem(last=False)
    return value
