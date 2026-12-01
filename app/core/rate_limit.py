import time
from collections import defaultdict


class RateLimiter:
    def __init__(self):
        self._attempts: dict[str, list[float]] = defaultdict(list)

    def check(self, key: str, max_attempts: int = 10, window: int = 60) -> None:
        now = time.monotonic()
        attempts = [t for t in self._attempts[key] if now - t < window]
        if attempts:
            self._attempts[key] = attempts
        else:
            self._attempts.pop(key, None)
        if len(attempts) >= max_attempts:
            raise PermissionError("Too many requests. Try again later.")
        attempts.append(now)
        self._attempts[key] = attempts


rate_limiter = RateLimiter()


def rate_limit_check(key: str, max_attempts: int = 10, window: int = 60) -> None:
    rate_limiter.check(key, max_attempts, window)
