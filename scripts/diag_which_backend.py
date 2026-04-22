"""
Check which backend the running service is connected to.
Tests by writing via API, then querying each backend directly.
"""
import asyncio, sys, json
sys.stdout.reconfigure(encoding='utf-8')

async def check_qdrant_native():
    """Check Qdrant on port 6333 (native)"""
    try:
        from qdrant_client import AsyncQdrantClient
        client = AsyncQdrantClient(host='localhost', port=6333)
        collections = await client.get_collections()
        print(f"Qdrant native (6333): collections = {[c.name for c in collections.collections]}")
        for col in collections.collections:
            info = await client.get_collection(col.name)
            print(f"  '{col.name}': {info.points_count} points")
        await client.close()
    except Exception as e:
        print(f"Qdrant native (6333) error: {e}")

async def check_qdrant_docker():
    """Check Qdrant on port 6334 (Docker)"""
    try:
        from qdrant_client import AsyncQdrantClient
        client = AsyncQdrantClient(host='localhost', port=6334)
        collections = await client.get_collections()
        print(f"\nQdrant Docker (6334): collections = {[c.name for c in collections.collections]}")
        for col in collections.collections:
            info = await client.get_collection(col.name)
            print(f"  '{col.name}': {info.points_count} points")
        await client.close()
    except Exception as e:
        print(f"Qdrant Docker (6334) error: {e}")

async def check_redis_native():
    """Check Redis on port 6379"""
    try:
        import redis.asyncio as aioredis
        r = aioredis.Redis(host='localhost', port=6379, decode_responses=True)
        keys = []
        async for key in r.scan(match="*diag-multi*"):
            keys.append(key)
            if len(keys) >= 20:
                break
        print(f"\nRedis native (6379): {len(keys)} keys matching 'diag-multi'")
        for k in keys[:5]:
            print(f"  {k}")
        await r.aclose()
    except Exception as e:
        print(f"Redis native (6379) error: {e}")

async def check_redis_docker():
    """Check Redis on port 6380"""
    try:
        import redis.asyncio as aioredis
        r = aioredis.Redis(host='localhost', port=6380, decode_responses=True)
        keys = []
        async for key in r.scan(match="*diag-multi*"):
            keys.append(key)
            if len(keys) >= 20:
                break
        print(f"\nRedis Docker (6380): {len(keys)} keys matching 'diag-multi'")
        for k in keys[:5]:
            print(f"  {k}")
        await r.aclose()
    except Exception as e:
        print(f"Redis Docker (6380) error: {e}")

async def check_pg_docker():
    """Check PG on port 5433"""
    try:
        import asyncio
        import asyncpg
        conn = await asyncpg.connect(
            host='localhost', port=5433,
            user='memuser', password='mempass',
            database='memorydb'
        )
        # Check mid_term_log
        rows = await conn.fetch("SELECT COUNT(*) as cnt FROM mid_term_log WHERE metadata->>'namespace' LIKE $1", '%diag-multi%')
        print(f"\nPG Docker (5433): mid_term_log rows for diag-multi: {rows[0]['cnt']}")

        # Check facts
        try:
            rows2 = await conn.fetch("SELECT COUNT(*) as cnt FROM facts WHERE namespace LIKE $1", '%diag-multi%')
            print(f"PG Docker (5433): facts rows for diag-multi: {rows2[0]['cnt']}")
        except Exception as e:
            print(f"PG Docker (5433): facts table error: {e}")

        await conn.close()
    except Exception as e:
        print(f"PG Docker (5433) error: {e}")

async def main():
    await check_qdrant_native()
    await check_qdrant_docker()
    await check_redis_native()
    await check_redis_docker()
    await check_pg_docker()

asyncio.run(main())
