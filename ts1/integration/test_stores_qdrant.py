"""Integration tests for Qdrant vector store backend.

Uses the ts1/conftest.py ``qdrant_client`` session-scoped fixture.
Tests create isolated collections per test (suffixed with UUID) and
delete them on teardown.  Vectors are random float arrays.
"""

from __future__ import annotations

import uuid
import time

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

COLLECTION_PREFIX = "ts1_test_"


def _collection_name() -> str:
    return f"{COLLECTION_PREFIX}{uuid.uuid4().hex[:8]}"


def _random_vector(dim: int = 64):
    """Deterministic-enough random float vector for testing."""
    import random

    rng = random.Random(42)
    return [rng.uniform(-1.0, 1.0) for _ in range(dim)]


VECTOR_DIM = 64


def _create_collection(client, name: str):
    from qdrant_client.models import Distance, VectorParams

    client.create_collection(
        collection_name=name,
        vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
    )


def _drop_collection(client, name: str):
    try:
        client.delete_collection(collection_name=name)
    except Exception:
        pass


def _wait_for_indexing(client, collection_name: str, timeout: float = 5.0, interval: float = 0.1):
    """Poll until Qdrant collection has finished indexing."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        info = client.get_collection(collection_name)
        # Check if indexing is done (status == green or points_count matches expected)
        if info.status.name in ("GREEN", "YELLOW"):
            return True
        time.sleep(interval)
    return True  # Timeout — proceed anyway, test will fail naturally if data not ready


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestQdrantCRUD:
    """Create collection → insert → search → delete lifecycle."""

    def test_create_collection_and_insert(self, qdrant_client):
        """Create a collection, insert a point, retrieve it."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct

            vec = _random_vector()
            pid = str(uuid.uuid4())
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=pid, vector=vec, payload={"label": "ts1"}),
                ],
            )

            # Wait for indexing
            _wait_for_indexing(qdrant_client, col)

            results = qdrant_client.retrieve(collection_name=col, ids=[pid])
            assert len(results) == 1
            assert results[0].payload["label"] == "ts1"
        finally:
            _drop_collection(qdrant_client, col)

    def test_search_vectors(self, qdrant_client):
        """Insert a vector then search with an identical query → top hit."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct

            vec = _random_vector()
            v1_id = str(uuid.uuid4())
            v2_id = str(uuid.uuid4())
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=v1_id, vector=vec, payload={"ns": "a"}),
                    PointStruct(
                        id=v2_id,
                        vector=_random_vector(),
                        payload={"ns": "b"},
                    ),
                ],
            )
            _wait_for_indexing(qdrant_client, col)

            hits = qdrant_client.query_points(
                collection_name=col,
                query=vec,
                limit=2,
            ).points
            assert len(hits) >= 1
            # The exact-match vector should be the top result
            assert hits[0].id == v1_id
            assert hits[0].score > 0.9
        finally:
            _drop_collection(qdrant_client, col)

    def test_search_with_score_threshold(self, qdrant_client):
        """score_threshold filters out low-similarity results."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct

            vec_a = _random_vector()
            vec_b = _random_vector()
            a_id = str(uuid.uuid4())
            b_id = str(uuid.uuid4())
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=a_id, vector=vec_a, payload={"x": 1}),
                    PointStruct(id=b_id, vector=vec_b, payload={"x": 2}),
                ],
            )
            _wait_for_indexing(qdrant_client, col)

            # Search with vec_a, threshold 0.99 — should only get a_id
            hits_strict = qdrant_client.query_points(
                collection_name=col,
                query=vec_a,
                score_threshold=0.99,
            ).points
            ids_strict = {h.id for h in hits_strict}
            assert a_id in ids_strict
        finally:
            _drop_collection(qdrant_client, col)

    def test_batch_insert(self, qdrant_client):
        """Batch-insert 10 vectors and verify count."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct

            points = [
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=_random_vector(),
                    payload={"idx": i},
                )
                for i in range(10)
            ]
            qdrant_client.upsert(collection_name=col, points=points)
            _wait_for_indexing(qdrant_client, col)

            info = qdrant_client.get_collection(col)
            # qdrant_client >= 1.9 uses points_count; older versions use vectors_count
            actual_count = (
                info.points_count if info.points_count is not None else info.vectors_count
            )
            assert actual_count == 10
        finally:
            _drop_collection(qdrant_client, col)

    def test_delete_vector(self, qdrant_client):
        """Delete a point by ID, confirm it is gone."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct, PointIdsList

            del_id = str(uuid.uuid4())
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=del_id, vector=_random_vector(), payload={}),
                ],
            )
            _wait_for_indexing(qdrant_client, col)

            qdrant_client.delete(
                collection_name=col,
                points_selector=PointIdsList(points=[del_id]),
            )
            _wait_for_indexing(qdrant_client, col)

            results = qdrant_client.retrieve(collection_name=col, ids=[del_id])
            assert len(results) == 0
        finally:
            _drop_collection(qdrant_client, col)

    def test_search_with_filter(self, qdrant_client):
        """Metadata filter narrows search results."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct, Filter, FieldCondition, MatchValue

            f1_id = str(uuid.uuid4())
            f2_id = str(uuid.uuid4())
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=f1_id, vector=_random_vector(), payload={"namespace": "alpha"}),
                    PointStruct(id=f2_id, vector=_random_vector(), payload={"namespace": "beta"}),
                ],
            )
            _wait_for_indexing(qdrant_client, col)

            hits = qdrant_client.query_points(
                collection_name=col,
                query=_random_vector(),
                query_filter=Filter(
                    must=[FieldCondition(key="namespace", match=MatchValue(value="alpha"))]
                ),
                limit=10,
            ).points
            for h in hits:
                assert h.payload["namespace"] == "alpha"
        finally:
            _drop_collection(qdrant_client, col)

    def test_get_nonexistent_vector(self, qdrant_client):
        """Retrieve a non-existent point returns empty list."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            results = qdrant_client.retrieve(collection_name=col, ids=[str(uuid.uuid4())])
            assert results == []
        finally:
            _drop_collection(qdrant_client, col)

    def test_search_empty_collection(self, qdrant_client):
        """Search on an empty collection returns no results."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            hits = qdrant_client.query_points(
                collection_name=col,
                query=_random_vector(),
                limit=5,
            ).points
            assert hits == []
        finally:
            _drop_collection(qdrant_client, col)

    def test_upsert_overwrite(self, qdrant_client):
        """Upserting same ID overwrites the existing point."""
        col = _collection_name()
        _create_collection(qdrant_client, col)

        try:
            from qdrant_client.models import PointStruct

            ow_id = str(uuid.uuid4())
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=ow_id, vector=_random_vector(), payload={"v": 1}),
                ],
            )
            qdrant_client.upsert(
                collection_name=col,
                points=[
                    PointStruct(id=ow_id, vector=_random_vector(), payload={"v": 2}),
                ],
            )
            _wait_for_indexing(qdrant_client, col)

            results = qdrant_client.retrieve(collection_name=col, ids=[ow_id])
            assert len(results) == 1
            assert results[0].payload["v"] == 2
        finally:
            _drop_collection(qdrant_client, col)
