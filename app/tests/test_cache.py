import time

import pytest

from app.core.cache import InMemoryCache


@pytest.fixture
def cache():
    return InMemoryCache()


class TestInMemoryCache:
    def test_set_and_get(self, cache):
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_key(self, cache):
        assert cache.get("nonexistent") is None

    def test_get_expired_key(self, cache):
        cache.set("key2", "value2", ttl=0.1)
        assert cache.get("key2") == "value2"
        time.sleep(0.15)
        assert cache.get("key2") is None

    def test_delete_key(self, cache):
        cache.set("key3", "value3")
        cache.delete("key3")
        assert cache.get("key3") is None

    def test_clear_all(self, cache):
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert cache.get("a") is None
        assert cache.get("b") is None

    def test_set_overwrites_existing(self, cache):
        cache.set("key", "old")
        cache.set("key", "new")
        assert cache.get("key") == "new"

    def test_default_ttl(self, cache):
        assert cache._default_ttl == 300

    def test_stores_various_types(self, cache):
        cache.set("str", "hello")
        cache.set("int", 42)
        cache.set("list", [1, 2, 3])
        cache.set("dict", {"a": 1})
        cache.set("none", None)
        assert cache.get("str") == "hello"
        assert cache.get("int") == 42
        assert cache.get("list") == [1, 2, 3]
        assert cache.get("dict") == {"a": 1}
        assert cache.get("none") is None

    def test_expired_key_cleaned_on_get(self, cache):
        cache.set("short", "val", ttl=0.05)
        time.sleep(0.1)
        cache.get("short")
        assert "short" not in cache._store

    def test_multiple_keys_independent_ttl(self, cache):
        cache.set("long", "persistente", ttl=10)
        cache.set("short", "volatile", ttl=0.05)
        time.sleep(0.1)
        assert cache.get("long") == "persistente"
        assert cache.get("short") is None
