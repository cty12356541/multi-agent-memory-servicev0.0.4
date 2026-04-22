"""Integration tests for Redis short-term store backend.

Uses the ts1/conftest.py ``redis_client`` session-scoped fixture.
All keys use the ``ts1:test:redis:*`` prefix and are cleaned up after each test.
"""

from __future__ import annotations

import json
import time
import uuid

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PREFIX = "ts1:test:redis"


def _key(suffix: str) -> str:
    return f"{PREFIX}:{suffix}:{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRedisBasicOperations:
    """Redis set/get/delete/exists CRUD cycle."""

    def test_set_and_get(self, redis_client):
        """Write a value, read it back, verify round-trip."""
        key = _key("setget")
        value = json.dumps({"msg": "hello", "num": 42})

        redis_client.set(key, value)
        got = redis_client.get(key)

        assert got is not None
        assert json.loads(got) == {"msg": "hello", "num": 42}

        redis_client.delete(key)

    def test_get_nonexistent_key(self, redis_client):
        """Getting a key that was never set returns None."""
        key = _key("ghost")
        assert redis_client.get(key) is None

    def test_delete_key(self, redis_client):
        """Delete removes the key so subsequent get returns None."""
        key = _key("del")
        redis_client.set(key, "to-delete")

        assert redis_client.delete(key) == 1
        assert redis_client.get(key) is None

    def test_exists(self, redis_client):
        """EXISTS returns 1 for present keys and 0 otherwise."""
        key = _key("exists")
        assert redis_client.exists(key) == 0

        redis_client.set(key, "present")
        assert redis_client.exists(key) == 1

        redis_client.delete(key)
        assert redis_client.exists(key) == 0


class TestRedisTTL:
    """Redis SETEX, EXPIRE, TTL management."""

    def test_setex_and_ttl(self, redis_client):
        """SETEX sets key with TTL; TTL reports remaining seconds."""
        key = _key("setex")
        redis_client.setex(key, 60, "expiring")

        assert redis_client.get(key) == "expiring"
        ttl = redis_client.ttl(key)
        assert 0 < ttl <= 60

        redis_client.delete(key)

    def test_expire_updates_ttl(self, redis_client):
        """EXPIRE resets the TTL on an existing key."""
        key = _key("expire")
        redis_client.set(key, "long-lived")

        # Set initial 100s TTL
        redis_client.expire(key, 100)
        assert 0 < redis_client.ttl(key) <= 100

        # Shorten to 10s
        redis_client.expire(key, 10)
        ttl = redis_client.ttl(key)
        assert 0 < ttl <= 10

        redis_client.delete(key)

    def test_setex_auto_expires(self, redis_client):
        """Key set with very short TTL disappears after expiry."""
        key = _key("vanish")
        redis_client.setex(key, 1, "gone-soon")
        assert redis_client.get(key) == "gone-soon"

        # Poll until key expires (TTL=1s)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if redis_client.get(key) is None:
                break
            time.sleep(0.1)
        assert redis_client.get(key) is None


class TestRedisDataStructures:
    """Redis INCR, sorted sets (ZADD/ZREVRANGE), hashes (HSET/HGETALL)."""

    def test_incr_and_get(self, redis_client):
        """INCR atomically increments an integer key."""
        key = _key("incr")
        assert redis_client.incr(key) == 1
        assert redis_client.incr(key) == 2
        assert redis_client.incr(key) == 3
        assert int(redis_client.get(key)) == 3

        redis_client.delete(key)

    def test_zadd_and_zrevrange(self, redis_client):
        """ZADD adds members with scores; ZREVRANGE returns top-N by score."""
        key = _key("zset")

        redis_client.zadd(key, {"alice": 10, "bob": 30, "carol": 20})

        # Top 2 by score descending
        top2 = redis_client.zrevrange(key, 0, 1, withscores=True)
        assert len(top2) == 2
        names = [member for member, _score in top2]
        assert names[0] == "bob"   # score 30
        assert names[1] == "carol"  # score 20

        redis_client.delete(key)

    def test_hset_and_hgetall(self, redis_client):
        """HSET stores hash fields; HGETALL retrieves all fields."""
        key = _key("hash")

        redis_client.hset(key, mapping={"name": "agent-1", "status": "active", "count": 5})

        data = redis_client.hgetall(key)
        assert data["name"] == "agent-1"
        assert data["status"] == "active"
        assert data["count"] == "5"

        redis_client.delete(key)


class TestRedisPipeline:
    """Redis pipeline batch operations."""

    def test_pipeline_batch_set(self, redis_client):
        """Pipeline SET multiple keys, then verify all exist."""
        keys = {_key(f"pipe{i}"): f"value-{i}" for i in range(5)}

        pipe = redis_client.pipeline()
        for k, v in keys.items():
            pipe.set(k, v)
        results = pipe.execute()
        assert all(results)

        # Verify all keys
        for k, v in keys.items():
            assert redis_client.get(k) == v

        # Cleanup
        pipe = redis_client.pipeline()
        for k in keys:
            pipe.delete(k)
        pipe.execute()

    def test_pipeline_mixed_operations(self, redis_client):
        """Pipeline with mixed SET, INCR, EXPIRE commands."""
        str_key = _key("pstr")
        int_key = _key("pint")

        pipe = redis_client.pipeline()
        pipe.set(str_key, "hello")
        pipe.incr(int_key)
        pipe.incr(int_key)
        pipe.expire(str_key, 300)
        results = pipe.execute()

        assert all(results)

        assert redis_client.get(str_key) == "hello"
        assert int(redis_client.get(int_key)) == 2
        assert 0 < redis_client.ttl(str_key) <= 300

        redis_client.delete(str_key, int_key)


class TestRedisEdgeCases:
    """Edge cases: empty results, large values, overwrite."""

    def test_overwrite_existing_key(self, redis_client):
        """SET on existing key silently overwrites."""
        key = _key("overwrite")
        redis_client.set(key, "v1")
        redis_client.set(key, "v2")
        assert redis_client.get(key) == "v2"

        redis_client.delete(key)

    def test_large_value(self, redis_client):
        """Store and retrieve a large JSON payload."""
        key = _key("large")
        payload = {"items": [{"id": i, "data": "x" * 100} for i in range(100)]}
        serialized = json.dumps(payload)

        redis_client.set(key, serialized)
        got = redis_client.get(key)
        assert json.loads(got) == payload

        redis_client.delete(key)

    def test_delete_nonexistent_key(self, redis_client):
        """DELETE on a nonexistent key returns 0 (not an error)."""
        key = _key("ghost-del")
        assert redis_client.delete(key) == 0

    def test_incr_from_nonexistent(self, redis_client):
        """INCR on a nonexistent key starts from 0 then increments."""
        key = _key("newincr")
        assert redis_client.incr(key) == 1
        assert redis_client.get(key) == "1"

        redis_client.delete(key)
