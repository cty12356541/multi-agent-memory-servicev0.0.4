"""
Full end-to-end multi-dimensional storage test.
Writes data, verifies storage per dimension, then recalls and shows dimensions.
"""
import httpx, json, time, sys, asyncio, os

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

base = 'http://localhost:8000/api/v1'
NS = 'multi-dim-test-v1'

def sep(title=''):
    print(f'\n{"="*70}')
    if title:
        print(f'  {title}')
        print(f'{"="*70}')

async def login():
    r = httpx.post(f'{base}/auth/login', json={
        'username': 'e2e_tester', 'password': 'TestPass123!'
    }, timeout=10)
    token = r.json()['tokens']['access_token']
    return {'Authorization': f'Bearer {token}'}

async def write_test_data(headers):
    """Write test data that should trigger all dimensions."""
    test_memories = [
        {
            'content': '焊接车间配备8台FANUC R-2000iC/210F机器人，额定负载210kg，重复定位精度±0.3mm，用于卡车车架焊接作业。王工负责编程。',
            'expect': 'Qdrant + PG Facts + Neo4j + PG Log',
        },
        {
            'content': '一号产线采用Siemens S7-1500 CPU 1518-4作为主站，通过PROFINET连接32个ET200MP分布式I/O从站，扫描周期8ms',
            'expect': 'Qdrant + PG Facts + Neo4j + PG Log',
        },
        {
            'content': 'EtherCAT总线系统使用BECKHOFF CX2040主站，连接128个从站，分布式时钟同步精度<100ns，周期1ms',
            'expect': 'Qdrant + PG Facts + Neo4j + PG Log',
        },
        {
            'content': 'MES系统基于Siemens Opcenter平台，实现生产订单管理、工艺路线编排、物料齐套检查和完工报工全流程闭环',
            'expect': 'Qdrant + PG Log (可能没有实体关系)',
        },
    ]

    sep('PHASE 1: WRITE TEST DATA')
    write_results = []
    for i, tm in enumerate(test_memories):
        r = httpx.post(f'{base}/memory/write', json={
            'content': tm['content'],
            'namespace': NS,
            'agent_id': 'test-agent',
            'mem_type': 'knowledge'
        }, headers=headers, timeout=30)
        wr = r.json()
        content_msg = wr.get('content', '')
        routes_start = content_msg.find('[路由:')
        routes = content_msg[routes_start:] if routes_start >= 0 else 'unknown'
        result = {
            'id': wr.get('block_id'),
            'routes': routes,
            'expect': tm['expect'],
            'content_preview': tm['content'][:60],
        }
        write_results.append(result)
        print(f'\n  Write #{i+1}: {tm["content"][:50]}...')
        print(f'    ID: {result["id"]}')
        print(f'    Routes: {routes}')
        print(f'    Expected: {tm["expect"]}')

    return write_results

async def verify_storage_directly(write_results):
    """Check each storage backend directly to verify data landed."""
    sep('PHASE 2: VERIFY STORAGE PER DIMENSION')

    # 1. PostgreSQL mid_term_logs
    print('\n  [DIMENSION: PG Log - mid_term_logs]')
    try:
        import asyncpg
        conn = await asyncpg.connect(
            host='localhost', port=5433,
            user='memuser', password='mempass',
            database='memorydb'
        )
        rows = await conn.fetch(
            "SELECT event_id, content, metadata FROM mid_term_logs WHERE metadata->>'namespace' = $1",
            NS
        )
        print(f'    Count: {len(rows)}')
        for r in rows[:2]:
            meta = json.loads(r['metadata']) if r['metadata'] else {}
            print(f'    event_id={r["event_id"]} has_entities={bool(meta.get("entities"))} has_relations={bool(meta.get("relations"))}')
        await conn.close()
    except Exception as e:
        print(f'    ERROR: {e}')

    # 2. PostgreSQL facts
    print('\n  [DIMENSION: PG Facts - SPO Triples]')
    try:
        import asyncpg
        conn = await asyncpg.connect(
            host='localhost', port=5433,
            user='memuser', password='mempass',
            database='memorydb'
        )
        rows = await conn.fetch(
            "SELECT fact_id, subject, predicate, object FROM facts WHERE namespace = $1 LIMIT 10",
            NS
        )
        print(f'    Count: {len(rows)}')
        for r in rows[:5]:
            print(f'    {r["subject"]} --[{r["predicate"]}]--> {r["object"]}')
        await conn.close()
    except Exception as e:
        print(f'    ERROR: {e}')

    # 3. Qdrant vectors
    print('\n  [DIMENSION: Qdrant - Semantic Vectors]')
    try:
        from qdrant_client import AsyncQdrantClient
        client = AsyncQdrantClient(host='localhost', port=6333)
        # Search for our namespace
        from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter
        cfg_path = os.path.join(os.path.dirname(__file__), '..', 'configs', 'embedding.json')
        with open(cfg_path) as f:
            cfg = json.load(f)
        adapter = OllamaEmbeddingAdapter({
            'base_url': 'http://localhost:11434',
            'model': cfg['embedding']['model'],
        })
        vec = await adapter.embed_text('焊接机器人')
        results = await client.search(
            collection_name='memory_vectors',
            query_vector=vec,
            query_filter={'must': [{'key': 'namespace', 'match': {'value': NS}}]},
            limit=5,
            score_threshold=0.3,
        )
        print(f'    Count (search "焊接机器人"): {len(results)}')
        for r in results:
            meta = r.payload or {}
            content = meta.get('original_text', '') or meta.get('text', '') or meta.get('content', '')
            print(f'    score={r.score:.4f} has_entities={bool(meta.get("entities"))} content={content[:60]}')
        await client.close()
    except Exception as e:
        print(f'    ERROR: {e}')

    # 4. Neo4j graph
    print('\n  [DIMENSION: Neo4j - Entity Graph]')
    try:
        from neo4j import AsyncGraphDatabase
        driver = AsyncGraphDatabase.driver("bolt://localhost:7688", auth=("neo4j", "testpassword"))
        async with driver.session() as session:
            # Count nodes
            result = await session.run(
                "MATCH (n {namespace: $ns}) RETURN count(n) as cnt", ns=NS
            )
            records = await result.data()
            node_cnt = records[0]['cnt'] if records else 0
            print(f'    Nodes: {node_cnt}')

            # Count relationships
            result2 = await session.run(
                "MATCH (a {namespace: $ns})-[r]->(b) RETURN count(r) as cnt", ns=NS
            )
            records2 = await result2.data()
            rel_cnt = records2[0]['cnt'] if records2 else 0
            print(f'    Relationships: {rel_cnt}')

            # Sample nodes
            if node_cnt > 0:
                result3 = await session.run(
                    "MATCH (n {namespace: $ns}) RETURN n.name as name, labels(n) as labels LIMIT 5", ns=NS
                )
                records3 = await result3.data()
                for r in records3:
                    print(f'    Node: {r["name"]} {r["labels"]}')

            # Sample relationships
            if rel_cnt > 0:
                result4 = await session.run(
                    "MATCH (a {namespace: $ns})-[r]->(b) RETURN a.name as from, type(r) as rel, b.name as to LIMIT 5", ns=NS
                )
                records4 = await result4.data()
                for r in records4:
                    print(f'    Rel: {r["from"]} --[{r["rel"]}]--> {r["to"]}')

        await driver.close()
    except Exception as e:
        print(f'    ERROR: {e}')

async def recall_and_show_dimensions(headers):
    """Recall queries and show which dimensions returned results."""
    sep('PHASE 3: RECALL & SHOW DIMENSION SOURCES')

    queries = [
        ('焊接机器人负载能力', '应该命中: vector + mid_term + graph'),
        ('Siemens PLC PROFINET', '应该命中: vector + mid_term + facts + graph'),
        ('EtherCAT同步精度', '应该命中: vector + mid_term'),
        ('MES生产管理', '应该命中: vector + mid_term'),
    ]

    for query, expected in queries:
        print(f'\n  Query: "{query}" ({expected})')
        r = httpx.post(f'{base}/memory/recall', json={
            'query': query,
            'namespace': NS,
            'agent_id': 'test-agent',
            'limit': 10,
        }, headers=headers, timeout=60)
        rr = r.json()
        total = rr.get('total', 0)
        print(f'  Total: {total}')

        dim_counts = {}
        for mc in rr.get('memcubes', []):
            mem_type = mc.get('type', '?')
            meta = mc.get('metadata', {})
            layer = meta.get('_layer', meta.get('layer', '?'))
            reason = meta.get('reason', '?')
            score = meta.get('score', '?')
            confidence = meta.get('confidence', '?')
            content_obj = mc.get('content', {})
            if isinstance(content_obj, dict):
                text = content_obj.get('original_text', '')[:80]
                entities = content_obj.get('entities', [])
            else:
                text = str(content_obj)[:80]
                entities = []

            dim_key = f'{layer}({reason})'
            dim_counts[dim_key] = dim_counts.get(dim_key, 0) + 1

            print(f'    [{layer}] reason={reason} score={score} conf={confidence}')
            print(f'      entities={entities[:3]}')
            print(f'      text: {text}')

        print(f'  DIMENSION MAP: {dim_counts}')

async def main():
    headers = await login()
    write_results = await write_test_data(headers)

    print('\n  Waiting 10s for async processing...')
    await asyncio.sleep(10)

    await verify_storage_directly(write_results)
    await recall_and_show_dimensions(headers)

    sep('ALL TESTS COMPLETE')

asyncio.run(main())
