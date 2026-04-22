"""
API-level multi-dimensional storage diagnostic.
Writes test data and inspects which dimensions return results.
"""
import httpx, json, time, sys

sys.stdout.reconfigure(encoding='utf-8')
base = 'http://localhost:8000/api/v1'

# Login
r = httpx.post(f'{base}/auth/login', json={
    'username': 'e2e_tester', 'password': 'TestPass123!'
}, timeout=10)
token = r.json()['tokens']['access_token']
headers = {'Authorization': f'Bearer {token}'}

NS = 'diag-multi-v1'

# Write 3 test memories that should trigger different routing zones
test_data = [
    {
        'content': 'Fanuc 0i-MF数控系统用于DMG MORI NHX4000五轴加工中心，G代码编程采用G43刀具长度补偿，定位精度正负0.002mm。王工负责数控系统参数优化。',
        'desc': '有实体+关系（应该进Qdrant+PG Facts+Neo4j）',
    },
    {
        'content': '2024年设备台账统计：全厂CNC设备68台、工业机器人32台、PLC控制系统15套，设备资产总值1.2亿元',
        'desc': '有数字+实体（应该进Qdrant+PG Facts）',
    },
    {
        'content': 'PLC',
        'desc': '超短查询（不应该进Qdrant因为小于20字符）',
    },
]

for i, td in enumerate(test_data):
    print(f'\n{"="*60}')
    print(f'WRITE #{i+1}: {td["desc"]}')
    print(f'{"="*60}')
    r = httpx.post(f'{base}/memory/write', json={
        'content': td['content'],
        'namespace': NS,
        'agent_id': 'test-agent',
        'mem_type': 'knowledge'
    }, headers=headers, timeout=30)
    wr = r.json()
    print(f'  Status: {r.status_code}')
    print(f'  Success: {wr.get("success")}')
    print(f'  Block ID: {wr.get("block_id")}')
    # Extract routing info from response
    content_msg = wr.get('content', '')
    print(f'  Routes: {content_msg[content_msg.find("[路由:"): ] if "[路由:" in content_msg else "unknown"}')

# Wait for async writes to complete
print(f'\n{"="*60}')
print('Waiting 8s for async processing...')
print(f'{"="*60}')
time.sleep(8)

# Recall and inspect dimensions
recall_queries = [
    'Fanuc数控系统五轴加工中心',
    'CNC设备有多少台',
    'PLC',
]

for q in recall_queries:
    print(f'\n{"="*60}')
    print(f'RECALL: "{q}"')
    print(f'{"="*60}')
    r = httpx.post(f'{base}/memory/recall', json={
        'query': q,
        'namespace': NS,
        'agent_id': 'test-agent',
        'limit': 10,
    }, headers=headers, timeout=60)
    rr = r.json()
    total = rr.get('total', 0)
    print(f'  Total results: {total}')

    # Track which dimensions returned results
    dimensions = {}
    for mc in rr.get('memcubes', []):
        mem_type = mc.get('type', '?')
        meta = mc.get('metadata', {})
        reason = meta.get('reason', '?')
        layer = meta.get('_layer', meta.get('layer', '?'))
        score = meta.get('score', '?')
        confidence = meta.get('confidence', '?')

        content_obj = mc.get('content', {})
        if isinstance(content_obj, dict):
            text = content_obj.get('original_text', '')[:100]
            entities = content_obj.get('entities', [])
            keywords = content_obj.get('keywords', [])
        else:
            text = str(content_obj)[:100]
            entities = []
            keywords = []

        dim_key = f'{mem_type}|{layer}'
        if dim_key not in dimensions:
            dimensions[dim_key] = 0
        dimensions[dim_key] += 1

        print(f'  [{mem_type}] layer={layer} reason={reason} conf={confidence} score={score}')
        print(f'    entities={entities[:5]} keywords={keywords[:5]}')
        print(f'    text: {text}')
        print()

    print(f'  DIMENSION SUMMARY: {dict(dimensions)}')

print(f'\n{"="*60}')
print('DIAGNOSTIC COMPLETE')
print(f'{"="*60}')
