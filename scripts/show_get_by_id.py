import sys, json, asyncio
sys.stdout.reconfigure(encoding='utf-8')

async def test():
    import httpx
    client = httpx.AsyncClient(base_url='http://localhost:8000', timeout=60)
    
    r = await client.post('/api/v1/auth/login', json={'username':'e2e_tester','password':'TestPass123!'})
    token = r.json()['tokens']['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    
    # Get a few block IDs from recall results
    block_ids = [
        'mid_dx_20260420_60ee9ae1',   # 马化腾腾讯
        'mid_dx_20260420_203d07fa',   # Python机器学习
        'mid_dx_20260420_e1b8cb42',   # 李四王五
        'mid_dx_20260420_f28d11c4',   # RLHF
        'mid_dx_20260420_9c47efad',   # 阿里营收
    ]
    
    for bid in block_ids:
        print(f'\n{"="*70}')
        print(f'GET /api/v1/memory/{bid}')
        print(f'{"="*70}')
        
        r = await client.get(f'/api/v1/memory/{bid}?namespace=recall-test', headers=headers)
        if r.status_code != 200:
            print(f'  状态码: {r.status_code}')
            print(f'  响应: {r.text[:200]}')
            continue
        
        data = r.json()
        item = data.get('item', data)
        
        print(f'  event_id:    {item.get("event_id", "")}')
        print(f'  event_type:  {item.get("event_type", "")}')
        print(f'  原文:        {item.get("content", "")}')
        
        meta = item.get('metadata', {})
        if meta:
            print(f'  --- NLP 元数据 ---')
            if meta.get('namespace'):
                print(f'  namespace:     {meta["namespace"]}')
            if meta.get('memcube_type'):
                print(f'  memcube_type:  {meta["memcube_type"]}')
            if meta.get('entities'):
                print(f'  实体:          {meta["entities"]}')
            if meta.get('keywords'):
                print(f'  关键词:        {meta["keywords"]}')
            if meta.get('relations'):
                print(f'  关系:          {meta["relations"]}')
            if meta.get('emotional'):
                print(f'  情感:          {meta["emotional"]}')
            if meta.get('sensitivity'):
                print(f'  敏感度:        {meta["sensitivity"]}')
            if meta.get('importance_score'):
                print(f'  重要度:        {meta["importance_score"]}')
            if meta.get('entity_types'):
                print(f'  实体类型:      {json.dumps(meta["entity_types"], ensure_ascii=False)}')
            if meta.get('nlp_model'):
                print(f'  NLP模型:       {meta["nlp_model"]}')
    
    await client.aclose()

asyncio.run(test())
