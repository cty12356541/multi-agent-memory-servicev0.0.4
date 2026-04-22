"""
Inspect write response detail to understand what data is available per dimension.
"""
import httpx, json, sys, asyncio

sys.stdout.reconfigure(encoding='utf-8')
base = 'http://localhost:8000/api/v1'

async def main():
    # Login
    r = httpx.post(f'{base}/auth/login', json={
        'username': 'e2e_tester', 'password': 'TestPass123!'
    }, timeout=10)
    token = r.json()['tokens']['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    NS = 'inspect-test'

    content = '焊接车间配备8台FANUC R-2000iC/210F机器人，额定负载210kg，重复定位精度±0.3mm，用于卡车车架焊接作业。王工负责编程。'

    print("=" * 70)
    print("WRITE REQUEST")
    print("=" * 70)
    print(f"Content: {content}")

    r = httpx.post(f'{base}/memory/write', json={
        'content': content,
        'namespace': NS,
        'agent_id': 'test-agent',
        'mem_type': 'knowledge'
    }, headers=headers, timeout=30)
    wr = r.json()
    print(f"\nWRITE RESPONSE (full):")
    print(json.dumps(wr, indent=2, ensure_ascii=False))

    # Wait for async writes
    print("\nWaiting 8s for async writes...")
    await asyncio.sleep(8)

    # Now query each backend directly to see what landed
    print("\n" + "=" * 70)
    print("PER-DIMENSION DATA CHECK")
    print("=" * 70)

    mem_id = wr.get('block_id', '')
    print(f"\nmem_id: {mem_id}")

    # 1. PG Log
    print("\n--- [PG LOG] mid_term_logs ---")
    try:
        import asyncpg
        conn = await asyncpg.connect(
            host='localhost', port=5433,
            user='memuser', password='mempass',
            database='memorydb'
        )
        row = await conn.fetchrow(
            "SELECT event_id, content, metadata FROM mid_term_logs WHERE event_id = $1", mem_id
        )
        if row:
            meta = json.loads(row['metadata']) if row['metadata'] else {}
            print(f"  event_id: {row['event_id']}")
            print(f"  content: {row['content']}")
            print(f"  entities: {meta.get('entities', [])}")
            print(f"  entity_types: {meta.get('entity_types', {})}")
            print(f"  relations: {meta.get('relations', [])}")
            print(f"  keywords: {meta.get('keywords', [])}")
            print(f"  importance_score: {meta.get('importance_score')}")
        else:
            print("  NOT FOUND")
        await conn.close()
    except Exception as e:
        print(f"  ERROR: {e}")

    # 2. PG Facts
    print("\n--- [PG FACTS] SPO triples ---")
    try:
        import asyncpg
        conn = await asyncpg.connect(
            host='localhost', port=5433,
            user='memuser', password='mempass',
            database='memorydb'
        )
        rows = await conn.fetch(
            "SELECT fact_id, subject, predicate, object FROM facts WHERE fact_id LIKE $1",
            f"fact_{mem_id}%"
        )
        print(f"  Found {len(rows)} facts:")
        for r in rows:
            print(f"    {r['subject']} --[{r['predicate']}]--> {r['object']}")
        await conn.close()
    except Exception as e:
        print(f"  ERROR: {e}")

    # 3. Neo4j
    print("\n--- [NEO4J] Entity nodes & relationships ---")
    try:
        from neo4j import AsyncGraphDatabase
        driver = AsyncGraphDatabase.driver("bolt://localhost:7688", auth=("neo4j", "testpassword"))
        async with driver.session() as session:
            nodes = await session.run(
                "MATCH (n {namespace: $ns}) RETURN n.name as name, labels(n) as labels", ns=NS
            )
            node_data = await nodes.data()
            print(f"  Nodes ({len(node_data)}):")
            for n in node_data:
                print(f"    {n['name']} {n['labels']}")

            rels = await session.run(
                "MATCH (a {namespace: $ns})-[r]->(b {namespace: $ns}) RETURN a.name as from, type(r) as rel, b.name as to, properties(r) as props",
                ns=NS
            )
            rel_data = await rels.data()
            print(f"  Relationships ({len(rel_data)}):")
            for r in rel_data:
                props = r.get('props', {})
                print(f"    {r['from']} --[{r['rel']}]--> {r['to']} props={props}")
        await driver.close()
    except Exception as e:
        print(f"  ERROR: {e}")

    # 4. Qdrant - search for this specific vector
    print("\n--- [QDRANT] Semantic vector ---")
    try:
        from qdrant_client import AsyncQdrantClient
        client = AsyncQdrantClient(host='localhost', port=6333)
        # Retrieve by ID
        from qdrant_client.models import PointIdsList
        from uuid import UUID
        try:
            points = await client.retrieve(
                collection_name='memory_vectors',
                ids=[mem_id],
                with_payload=True,
                with_vectors=False,
            )
            if points:
                p = points[0]
                payload = p.payload or {}
                print(f"  ID: {p.id}")
                print(f"  original_text: {payload.get('original_text', '')}")
                print(f"  entities: {payload.get('entities', [])}")
                print(f"  entity_types: {payload.get('entity_types', {})}")
                print(f"  keywords: {payload.get('keywords', [])}")
                print(f"  importance_score: {payload.get('importance_score')}")
            else:
                print(f"  NOT FOUND (may use different ID format)")
        except Exception as e2:
            print(f"  Retrieve error: {e2}")
        await client.close()
    except Exception as e:
        print(f"  ERROR: {e}")

    # 5. Recall and check dimensions
    print("\n--- [RECALL] Multi-dimension results ---")
    r = httpx.post(f'{base}/memory/recall', json={
        'query': '焊接机器人负载',
        'namespace': NS,
        'agent_id': 'test-agent',
        'limit': 10,
    }, headers=headers, timeout=60)
    rr = r.json()
    print(f"  Total: {rr.get('total', 0)}")
    for mc in rr.get('memcubes', []):
        mtype = mc.get('type', '?')
        meta = mc.get('metadata', {})
        layer = meta.get('_layer', meta.get('layer', '?'))
        reason = meta.get('reason', '?')
        score = meta.get('score', '?')
        content_obj = mc.get('content', {})
        text = content_obj.get('original_text', '') if isinstance(content_obj, dict) else str(content_obj)
        entities = content_obj.get('entities', []) if isinstance(content_obj, dict) else []
        rels_in_content = content_obj.get('relations', []) if isinstance(content_obj, dict) else []
        print(f"\n  [{mtype}] layer={layer} via={reason} score={score}")
        print(f"    text: {text}")
        print(f"    entities: {entities}")
        print(f"    content.relations: {rels_in_content}")
        # Show relation edges if graph
        if mtype == 'long_term_graph':
            edges = meta.get('relationship_edges', [])
            print(f"    graph_edges: {edges}")
            print(f"    entity_type: {meta.get('entity_type', '?')}")
        # Show triple if relational
        if mtype == 'long_term_relational':
            triple = meta.get('triple', {})
            print(f"    triple: {triple}")

asyncio.run(main())
