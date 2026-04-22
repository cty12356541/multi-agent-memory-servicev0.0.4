"""
Check which stores the running service is actually connected to.
Also test Neo4j recall directly.
"""
import httpx, json, sys, asyncio, os

sys.stdout.reconfigure(encoding='utf-8')
base = 'http://localhost:8000/api/v1'

async def check():
    # Login
    r = httpx.post(f'{base}/auth/login', json={
        'username': 'e2e_tester', 'password': 'TestPass123!'
    }, timeout=10)
    token = r.json()['tokens']['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    NS = 'diag-multi-v1'

    # Test 1: Direct Neo4j query via the service's internal stores
    # We can't access internal stores directly from outside,
    # but we can observe whether graph results appear in recall
    print("=" * 60)
    print("Testing Neo4j Graph Recall via API")
    print("=" * 60)

    # First, write data that should go to Neo4j
    write_content = '焊接车间配备8台FANUC R-2000iC/210F机器人，额定负载210kg，重复定位精度正负0.3mm，用于卡车车架焊接作业。王工负责编程。'
    r = httpx.post(f'{base}/memory/write', json={
        'content': write_content,
        'namespace': NS,
        'agent_id': 'test-agent',
        'mem_type': 'knowledge'
    }, headers=headers, timeout=30)
    wr = r.json()
    print(f"Write: success={wr.get('success')} block_id={wr.get('block_id')}")
    content_msg = wr.get('content', '')
    routes = content_msg[content_msg.find("[路由:"): ] if "[路由:" in content_msg else "unknown"
    print(f"  Routes: {routes}")

    # Wait for async writes
    print("\nWaiting 10s for async writes (Neo4j + Qdrant)...")
    await asyncio.sleep(10)

    # Recall with a query that should match via graph
    print("\n--- Recall: 'FANUC机器人焊接' ---")
    r = httpx.post(f'{base}/memory/recall', json={
        'query': 'FANUC机器人焊接',
        'namespace': NS,
        'agent_id': 'test-agent',
        'limit': 10,
    }, headers=headers, timeout=60)
    rr = r.json()
    print(f"Total: {rr.get('total', 0)}")
    layers_found = set()
    for mc in rr.get('memcubes', []):
        layer = mc.get('type', '?')
        meta = mc.get('metadata', {})
        reason = meta.get('reason', '?')
        _layer = meta.get('_layer', meta.get('layer', '?'))
        layers_found.add(f"{layer}|{_layer}")
        content_obj = mc.get('content', {})
        text = content_obj.get('original_text', '')[:80] if isinstance(content_obj, dict) else str(content_obj)[:80]
        print(f"  [{layer}] _layer={_layer} reason={reason}")
        print(f"    text: {text}")
    print(f"\n  Layers found: {layers_found}")
    print(f"  Graph layer present: {'long_term_graph' in str(layers_found)}")

    # Test 2: Check if the service has Neo4j connected
    # by looking at what stores initialized
    print("\n\n--- Store connectivity check ---")
    # Try to trigger graph-specific recall via internal state
    # We can check by examining which stores were listed in write response
    if 'neo4j' in routes.lower():
        print("  Neo4j WAS targeted during write")
    else:
        print("  Neo4j WAS NOT targeted during write")

    # Now let's check if Neo4j actually has data by trying docker port
    print("\n--- Direct Docker Neo4j check (port 7688) ---")
    try:
        from neo4j import AsyncGraphDatabase
        driver = AsyncGraphDatabase.driver("bolt://localhost:7688", auth=("neo4j", "password"))
        async with driver.session() as session:
            result = await session.run("MATCH (n {namespace: $ns}) RETURN count(n) as cnt", ns=NS)
            records = await result.data()
            cnt = records[0]['cnt'] if records else 0
            print(f"  Neo4j nodes for '{NS}' via Docker port 7688: {cnt}")

            result2 = await session.run("MATCH (n {namespace: $ns})-[r]->(m) RETURN count(r) as cnt", ns=NS)
            records2 = await result2.data()
            cnt2 = records2[0]['cnt'] if records2 else 0
            print(f"  Neo4j relationships for '{NS}' via Docker port 7688: {cnt2}")

            # Sample
            result3 = await session.run(
                "MATCH (n {namespace: $ns}) RETURN n.name as name, labels(n) as labels LIMIT 5",
                ns=NS
            )
            records3 = await result3.data()
            for rec in records3:
                print(f"    Node: {rec.get('name')} [{rec.get('labels')}]")

            result4 = await session.run(
                "MATCH (a {namespace: $ns})-[r]->(b) RETURN a.name as from, type(r) as rel, b.name as to LIMIT 5",
                ns=NS
            )
            records4 = await result4.data()
            for rec in records4:
                print(f"    Rel: {rec.get('from')} --[{rec.get('rel')}]--> {rec.get('to')}")

        await driver.close()
    except Exception as e:
        print(f"  Docker Neo4j connection failed: {e}")

asyncio.run(check())
