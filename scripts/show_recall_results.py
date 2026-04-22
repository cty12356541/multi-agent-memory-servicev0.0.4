import sys, json, asyncio
sys.stdout.reconfigure(encoding='utf-8')

async def test():
    import httpx
    client = httpx.AsyncClient(base_url='http://localhost:8000', timeout=60)
    
    r = await client.post('/api/v1/auth/login', json={'username':'e2e_tester','password':'TestPass123!'})
    token = r.json()['tokens']['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    
    queries = [
        '张三阿里巴巴',
        '深度学习用什么语言开发',
        '李四的下属做了什么',
        '马化腾和微信的关系',
        'RLHF是什么',
        '阿里巴巴营收多少',
        '不知道什么内容xyzabc',
    ]
    
    sep = '=' * 70
    
    for q in queries:
        print(f'\n{sep}')
        print(f'查询: {q}')
        print(sep)
        
        r = await client.post('/api/v1/memory/recall', json={
            'query': q, 'namespace': 'recall-test', 'agent_id': 'test-agent', 'limit': 5
        }, headers=headers)
        data = r.json()
        
        total = data.get("total", 0)
        print(f'返回总数: {total}')
        print()
        
        if total == 0:
            print('  (无结果)')
            continue
        
        for i, mc in enumerate(data.get('memcubes', [])):
            print(f'  --- 结果 #{i+1} ---')
            print(f'  mem_id:  {mc.get("mem_id", "")}')
            print(f'  type:    {mc.get("type", "")}')
            print(f'  score:   {mc.get("score", "")}')
            
            content = mc.get('content', {})
            orig = content.get('original_text', '')
            print(f'  原文:    {orig}')
            
            if content.get('entities'):
                print(f'  实体:    {content["entities"]}')
            if content.get('keywords'):
                print(f'  关键词:  {content["keywords"]}')
            if content.get('relations'):
                print(f'  关系:    {content["relations"]}')
            
            meta = mc.get('metadata', {})
            if meta:
                if meta.get('emotional'):
                    print(f'  情感:    {meta["emotional"]}')
                if meta.get('memcube_type'):
                    print(f'  MemCube类型: {meta["memcube_type"]}')
                if meta.get('layer'):
                    print(f'  存储层:  {meta["layer"]}')
            print()
    
    await client.aclose()

asyncio.run(test())
