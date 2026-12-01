import time

import pytest

from app.core.rate_limit import RateLimiter, rate_limiter


@pytest.fixture
def limiter():
    return RateLimiter()


class TestRateLimiter:
    def test_allows_within_limit(self, limiter):
        for _ in range(5):
            limiter.check("test_key", max_attempts=10, window=60)

    def test_raises_when_exceeded(self, limiter):
        for _ in range(10):
            limiter.check("exceed_key", max_attempts=10, window=60)
        with pytest.raises(PermissionError, match="Too many requests"):
            limiter.check("exceed_key", max_attempts=10, window=60)

    def test_different_keys_independent(self, limiter):
        for _ in range(10):
            limiter.check("key_a", max_attempts=10, window=60)
        limiter.check("key_b", max_attempts=10, window=60)

    def test_old_attempts_expire(self, limiter):
        limiter.check("window_key", max_attempts=2, window=0.1)
        time.sleep(0.15)
        limiter.check("window_key", max_attempts=2, window=0.1)
        limiter.check("window_key", max_attempts=2, window=0.1)

    def test_module_level_singleton(self):
        assert isinstance(rate_limiter, RateLimiter)
