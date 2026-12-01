import time
from typing import Any


class InMemoryCache:
    def __init__(self):
        self._store: dict[str, tuple[Any, float]] = {}
        self._default_ttl = 300

    def get(self, key: str) -> Any | None:
        if key in self._store:
            value, expiry = self._store[key]
            if expiry == 0 or time.monotonic() < expiry:
                return value
            del self._store[key]
        return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        ttl = ttl if ttl is not None else self._default_ttl
        expiry = time.monotonic() + ttl if ttl > 0 else 0
        self._store[key] = (value, expiry)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()


cache = InMemoryCache()
