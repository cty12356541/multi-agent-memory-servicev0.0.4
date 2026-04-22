"""
Check if Neo4j actually has data by connecting directly to Docker Neo4j.
"""
import asyncio
from neo4j import AsyncGraphDatabase

NEO4J_URI = "bolt://localhost:7688"
NEO4J_USER = "neo4j"
NEO4J_PASS = "testpassword"

async def check():
    driver = AsyncGraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))
    async with driver.session() as session:
        # Check all namespaces
        result = await session.run("MATCH (n) WHERE n.namespace IS NOT NULL RETURN n.namespace as ns, count(n) as cnt")
        records = await result.data()
        print("Neo4j nodes by namespace:")
        for r in records:
            print(f"  {r['ns']}: {r['cnt']} nodes")

        # Check relationships
        result2 = await session.run("MATCH (n)-[r]->(m) WHERE n.namespace IS NOT NULL RETURN n.namespace as ns, count(r) as cnt")
        records2 = await result2.data()
        print("\nNeo4j relationships by namespace:")
        for r in records2:
            print(f"  {r['ns']}: {r['cnt']} relationships")

        # Sample some nodes
        result3 = await session.run("MATCH (n) WHERE n.namespace IS NOT NULL RETURN n.name as name, labels(n) as labels, n.namespace as ns LIMIT 10")
        records3 = await result3.data()
        print("\nSample nodes:")
        for r in records3:
            print(f"  [{r['ns']}] {r['name']} {r['labels']}")

        # Sample some relationships
        result4 = await session.run("MATCH (a)-[r]->(b) WHERE a.namespace IS NOT NULL RETURN a.name as from, type(r) as rel, b.name as to, a.namespace as ns LIMIT 10")
        records4 = await result4.data()
        print("\nSample relationships:")
        for r in records4:
            print(f"  [{r['ns']}] {r['from']} --[{r['rel']}]--> {r['to']}")

        # Check specifically for test namespaces
        for ns in ['timing-v5', 'diag-multi-v1', 'diag-test', 'diag-test-002']:
            result5 = await session.run(
                "MATCH (n {namespace: $ns}) RETURN count(n) as cnt", ns=ns
            )
            records5 = await result5.data()
            cnt = records5[0]['cnt'] if records5 else 0
            print(f"\n  Namespace '{ns}': {cnt} nodes")

    await driver.close()
    print("\nDone.")

asyncio.run(check())
