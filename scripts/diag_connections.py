"""
Check which PostgreSQL the service uses, and whether Neo4j write is silently failing.
"""
import asyncio, sys, os
sys.stdout.reconfigure(encoding='utf-8')

# Add src to path so we can use the service's config loading
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

async def check():
    # Load service config (with .env)
    from memory_service.core.config import get_config
    config = get_config()
    print("=== Service Configuration ===")
    print(f"Redis: host={config.redis.host} port={config.redis.port}")
    print(f"Postgres: host={config.postgres.host} port={config.postgres.port} db={config.postgres.database} user={config.postgres.user}")
    print(f"Qdrant: host={config.qdrant.host} port={config.qdrant.port} collection={config.qdrant.collection_name}")
    print(f"Neo4j: uri={config.neo4j.uri} user={config.neo4j.user}")

    # Try connecting to PG with service config
    print("\n=== PostgreSQL Connection Test ===")
    try:
        import asyncpg
        conn = await asyncpg.connect(
            host=config.postgres.host or 'localhost',
            port=int(config.postgres.port or 5432),
            user=config.postgres.user or 'memuser',
            password=config.postgres.password or 'mempass',
            database=config.postgres.database or 'memorydb',
        )
        tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        print(f"PG tables: {[t['tablename'] for t in tables]}")
        for t in tables:
            cnt = await conn.fetchval(f"SELECT COUNT(*) FROM {t['tablename']}")
            print(f"  {t['tablename']}: {cnt} rows")
        await conn.close()
    except Exception as e:
        print(f"PG connection failed: {e}")

    # Try Neo4j with service config
    print("\n=== Neo4j Connection Test ===")
    neo4j_uri = config.neo4j.uri or 'bolt://localhost:7687'
    neo4j_user = config.neo4j.user or 'neo4j'
    neo4j_pass = config.neo4j.password or 'password'
    print(f"Connecting to: {neo4j_uri} as {neo4j_user}")
    try:
        from neo4j import AsyncGraphDatabase
        driver = AsyncGraphDatabase.driver(neo4j_uri, auth=(neo4j_user, neo4j_pass))
        async with driver.session() as session:
            result = await session.run("RETURN 1 as test")
            data = await result.data()
            print(f"Neo4j connection OK: {data}")
        await driver.close()
    except Exception as e:
        print(f"Neo4j connection failed: {e}")

    # Also try Docker Neo4j with correct password
    print("\n=== Docker Neo4j Connection Test ===")
    try:
        from neo4j import AsyncGraphDatabase
        driver = AsyncGraphDatabase.driver("bolt://localhost:7688", auth=("neo4j", "testpassword"))
        async with driver.session() as session:
            result = await session.run("RETURN 1 as test")
            data = await result.data()
            print(f"Docker Neo4j connection OK: {data}")
        await driver.close()
    except Exception as e:
        print(f"Docker Neo4j connection failed: {e}")

asyncio.run(check())
