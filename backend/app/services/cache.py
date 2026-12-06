import threading
import time
from typing import Any, Dict, Optional, Tuple


class TTLCache:
    """Thread-safe in-memory Time-To-Live cache implementing the Cache-Aside pattern."""

    def __init__(self, ttl_seconds: float = 30.0) -> None:
        self._ttl_seconds = ttl_seconds
        self._store: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        """Return cached value if present and not expired, else None."""
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        """Store a value under key with configured TTL."""
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, value)

    def clear(self) -> None:
        """Invalidate all cached entries."""
        with self._lock:
            self._store.clear()


feed_cache = TTLCache(ttl_seconds=30.0)


def get_feed_cache() -> TTLCache:
    """FastAPI dependency returning the shared feed TTL cache."""
    return feed_cache
