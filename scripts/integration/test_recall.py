"""测试召回功能"""
import requests
import json

BASE_URL = 'http://localhost:8001/api/v1'

def test_recall(query, label):
    print('=' * 50)
    print(f'测试召回：{label}')
    print('=' * 50)

    resp = requests.post(
        f'{BASE_URL}/memory/extended',
        json={
            'agent_name': 'test_agent',
            'token_key': 'tk_rw',
            'request': query,
            'workspace_id': 'default',
            'session_id': 'test-recall'
        },
        timeout=60
    )
    print(f'Status: {resp.status_code}')
    result = resp.json()
    print(f'Answer: {result.get("answer", "N/A")[:300]}')
    print(f'Memory blocks: {len(result.get("memory_blocks", []))}')
    for b in result.get('memory_blocks', [])[:5]:
        print(f'  [{b.get("memory_type", "?")}] {b.get("title", "")}: {b.get("content", "")[:100]}')
    print()

# 测试1：李明辉
test_recall('李明辉是谁', '李明辉')

# 测试2：手机号
test_recall('李总的手机号是多少', '手机号')

# 测试3：职位
test_recall('李总是什么职位', '职位')

# 测试4：邮箱
test_recall('李总的邮箱', '邮箱')
