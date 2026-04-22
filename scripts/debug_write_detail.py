"""Quick test: what does write API return? How to get NLP details."""
import httpx, json, sys, time
sys.stdout.reconfigure(encoding='utf-8')

base = 'http://localhost:8000/api/v1'
r = httpx.post(f'{base}/auth/login', json={'username': 'e2e_tester', 'password': 'TestPass123!'}, timeout=10)
token = r.json()['tokens']['access_token']
headers = {'Authorization': f'Bearer {token}'}

# Write one memory and dump full response
content = '焊接车间配备8台FANUC R-2000iC/210F机器人，额定负载210kg，重复定位精度±0.3mm，用于卡车车架焊接作业。王工负责编程。'
r = httpx.post(f'{base}/memory/write', json={
    'content': content,
    'namespace': 'debug-write-detail',
    'agent_id': 'test-agent',
    'mem_type': 'knowledge'
}, headers=headers, timeout=30)
print("=== WRITE RESPONSE ===")
print(json.dumps(r.json(), indent=2, ensure_ascii=False))

# Also recall and dump full response
time.sleep(8)
r2 = httpx.post(f'{base}/memory/recall', json={
    'query': 'FANUC机器人焊接',
    'namespace': 'debug-write-detail',
    'agent_id': 'test-agent',
    'limit': 5,
}, headers=headers, timeout=60)
print("\n=== RECALL RESPONSE ===")
print(json.dumps(r2.json(), indent=2, ensure_ascii=False)[:5000])
