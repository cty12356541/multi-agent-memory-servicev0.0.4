"""Quick test of all service ports"""
import asyncio

async def main():
    # PostgreSQL
    import asyncpg
    for port in [5432, 5433]:
        try:
            conn = await asyncio.wait_for(
                asyncpg.connect(host='localhost', port=port, database='memorydb',
                                user='memuser', password='mempass'),
                timeout=3
            )
            try:
                count = await conn.fetchval('SELECT count(*) FROM facts')
            except:
                count = 'table not found'
            print(f'PG on {port}: OK, facts={count}')
            await conn.close()
        except Exception as e:
            print(f'PG on {port}: FAIL - {type(e).__name__}: {str(e)[:60]}')

    # Neo4j
    try:
        from neo4j import AsyncGraphDatabase
        for port in [7687, 7688]:
            try:
                driver = AsyncGraphDatabase.driver(
                    f'bolt://localhost:{port}', auth=('neo4j', 'testpassword')
                )
                async with driver.session() as session:
                    result = await session.run('MATCH (n) RETURN count(n) as cnt')
                    record = await result.single()
                    cnt = record['cnt'] if record else 0
                await driver.close()
                print(f'Neo4j on {port}: OK, nodes={cnt}')
            except Exception as e:
                print(f'Neo4j on {port}: FAIL - {type(e).__name__}: {str(e)[:60]}')
    except ImportError:
        print('neo4j driver not available')

asyncio.run(main())
