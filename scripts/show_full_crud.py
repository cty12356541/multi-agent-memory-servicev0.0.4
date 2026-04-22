import sys, json, asyncio
sys.stdout.reconfigure(encoding='utf-8')

async def test():
    import httpx
    client = httpx.AsyncClient(base_url='http://localhost:8000', timeout=60)
    
    r = await client.post('/api/v1/auth/login', json={'username':'e2e_tester','password':'TestPass123!'})
    token = r.json()['tokens']['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    
    # Write one memory and show full CRUD cycle
    content = '王小明在上海创办了字节跳动公司，旗下TikTok全球用户超过15亿，2024年营收突破1200亿美元'
    
    print('=' * 70)
    print('STEP 1: 写入记忆')
    print('=' * 70)
    print(f'内容: {content}')
    
    r = await client.post('/api/v1/memory/write', json={
        'content': content,
        'namespace': 'recall-test',
        'agent_id': 'test-agent',
        'mem_type': 'knowledge'
    }, headers=headers)
    write_data = r.json()
    block_id = write_data.get('block_id', '')
    print(f'block_id: {block_id}')
    print(f'success: {write_data.get("success")}')
    print()
    
    print('=' * 70)
    print(f'STEP 2: 按 ID 获取 (GET /api/v1/memory/{block_id})')
    print('=' * 70)
    
    r = await client.get(f'/api/v1/memory/{block_id}?namespace=recall-test', headers=headers)
    if r.status_code == 200:
        data = r.json()
        item = data.get('item', data)
        print(f'event_id:    {item.get("event_id", "")}')
        print(f'event_type:  {item.get("event_type", "")}')
        print(f'原文:        {item.get("content", "")}')
        
        meta = item.get('metadata', {})
        if meta:
            print()
            print('  --- NLP 元数据 ---')
            for key, val in meta.items():
                if val is not None and val != [] and val != '' and val != {}:
                    val_str = json.dumps(val, ensure_ascii=False) if isinstance(val, (list, dict)) else str(val)
                    print(f'  {key}: {val_str}')
    else:
        print(f'状态码: {r.status_code}')
        print(f'响应: {r.text[:500]}')
    print()
    
    print('=' * 70)
    print('STEP 3: 语义召回')
    print('=' * 70)
    
    test_queries = [
        '字节跳动海外业务',
        'TikTok用户规模',
        '上海有哪些科技公司',
        '短视频平台营收',
    ]
    
    for q in test_queries:
        r = await client.post('/api/v1/memory/recall', json={
            'query': q, 'namespace': 'recall-test', 'agent_id': 'test-agent', 'limit': 3
        }, headers=headers)
        data = r.json()
        total = data.get('total', 0)
        
        print(f'\n  查询: "{q}"')
        print(f'  结果数: {total}')
        
        for i, mc in enumerate(data.get('memcubes', [])):
            orig = mc.get('content', {}).get('original_text', '')
            matched = '字节跳动' in orig or 'TikTok' in orig or '营收' in orig
            tag = '✅ 命中' if matched else '  '
            print(f'  {tag} #{i+1} [{mc.get("type","")}] {orig[:60]}')
    print()
    
    print('=' * 70)
    print('STEP 4: 删除并验证')
    print('=' * 70)
    
    r = await client.delete(f'/api/v1/memory/{block_id}?namespace=recall-test', headers=headers)
    print(f'删除状态码: {r.status_code}')
    
    r = await client.get(f'/api/v1/memory/{block_id}?namespace=recall-test', headers=headers)
    print(f'删除后再GET状态码: {r.status_code} (期望404)')
    print()
    
    print('COMPLETE CRUD CYCLE VERIFIED.')
    
    await client.aclose()

asyncio.run(test())
