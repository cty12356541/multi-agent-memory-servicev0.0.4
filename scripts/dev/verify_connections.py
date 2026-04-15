#!/usr/bin/env python
"""Database connection verification script"""
import asyncio
import sys

async def test_postgres():
    """Test PostgreSQL connection"""
    try:
        import asyncpg
        conn = await asyncpg.connect(
            host='localhost',
            port=5432,
            database='memory_service',
            user='postgres',
            password='postgres'
        )
        version = await conn.fetchval('SELECT version()')
        print(f"[OK] PostgreSQL connected: {version[:50]}...")
        await conn.close()
        return True
    except Exception as e:
        print(f"[FAIL] PostgreSQL connection failed: {e}")
        return False

async def test_redis():
    """Test Redis connection"""
    try:
        import redis.asyncio as redis
        r = await redis.from_url('redis://localhost:6379/0', decode_responses=True)
        await r.ping()
        info = await r.info('server')
        print(f"[OK] Redis connected: version {info.get('redis_version', 'unknown')}")
        await r.close()
        return True
    except Exception as e:
        print(f"[FAIL] Redis connection failed: {e}")
        return False

async def test_qdrant():
    """Test Qdrant connection"""
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(host='localhost', port=6333)
        collections = client.get_collections()
        print(f"[OK] Qdrant connected: {len(collections.collections)} collections")
        return True
    except Exception as e:
        print(f"[FAIL] Qdrant connection failed: {e}")
        return False

async def test_neo4j():
    """Test Neo4j connection"""
    try:
        from neo4j import AsyncGraphDatabase
        driver = AsyncGraphDatabase.driver(
            "bolt://localhost:7687",
            auth=("neo4j", "password")
        )
        driver.verify_connectivity()
        print("[OK] Neo4j connected successfully")
        await driver.close()
        return True
    except Exception as e:
        print(f"[FAIL] Neo4j connection failed: {e}")
        return False

async def main():
    """Run all connection tests"""
    print("=" * 60)
    print("Database Connection Verification")
    print("=" * 60)

    results = {
        'PostgreSQL': await test_postgres(),
        'Redis': await test_redis(),
        'Qdrant': await test_qdrant(),
        'Neo4j': await test_neo4j()
    }

    print("\n" + "=" * 60)
    print("Summary:")
    print("=" * 60)

    passed = sum(results.values())
    total = len(results)

    for db, status in results.items():
        symbol = "[OK]" if status else "[FAIL]"
        print(f"{symbol} {db}: {'Connected' if status else 'Failed'}")

    print(f"\nTotal: {passed}/{total} databases connected")

    if passed == total:
        print("\n[SUCCESS] All databases connected successfully!")
        return 0
    else:
        print(f"\n[WARNING] {total - passed} database(s) not available")
        print("   Service may run in degraded mode")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
