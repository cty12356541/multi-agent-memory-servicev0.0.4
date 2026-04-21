import requests
import json

r = requests.post('http://127.0.0.1:8000/api/v1/auth/login', json={'username':'test_e2e','password':'test1234'}, timeout=10)
token = r.json().get('tokens',{}).get('access_token')
h = {'Authorization': 'Bearer ' + token}

print("=== Test 1: Recall with correct agent_id ===")
r2 = requests.post('http://127.0.0.1:8000/api/v1/memory/recall', json={
    'query': '赵六的工作',
    'filters': {},
    'limit': 10,
    'namespace': 'test_recall_1',
    'agent_id': 'test_recall',
}, headers=h, timeout=30)
print('Status:', r2.status_code)
data = r2.json()
print('Results:', len(data.get('memcubes', [])))
for m in data.get('memcubes', []):
    c = m.get('content', {})
    t = c.get('original_text', '')
    print('  -', t[:60])

print()
print("=== Test 2: Recall without agent_id ===")
r3 = requests.post('http://127.0.0.1:8000/api/v1/memory/recall', json={
    'query': '赵六的工作',
    'filters': {},
    'limit': 10,
    'namespace': 'test_recall_1',
}, headers=h, timeout=30)
print('Status:', r3.status_code)
data3 = r3.json()
print('Results:', len(data3.get('memcubes', [])))
for m in data3.get('memcubes', []):
    c = m.get('content', {})
    t = c.get('original_text', '')
    print('  -', t[:60])

print()
print("=== Test 3: Write new data then recall ===")
wr = requests.post('http://127.0.0.1:8000/api/v1/memory/write', json={
    'content': '赵七是阿里巴巴的技术副总裁',
    'namespace': 'test_recall_3',
    'agent_id': 'debug_agent',
}, headers=h, timeout=60)
print('Write status:', wr.status_code)
print('Write response:', wr.json().get('content', '')[:100])

import time
time.sleep(1)

rr = requests.post('http://127.0.0.1:8000/api/v1/memory/recall', json={
    'query': '赵七',
    'filters': {},
    'limit': 10,
    'namespace': 'test_recall_3',
    'agent_id': 'debug_agent',
}, headers=h, timeout=30)
print('Recall status:', rr.status_code)
data_r = rr.json()
print('Results:', len(data_r.get('memcubes', [])))
for m in data_r.get('memcubes', []):
    c = m.get('content', {})
    t = c.get('original_text', '')
    print('  -', t[:60])

print()
print("=== Test 4: Recall with empty agent_id ===")
rr2 = requests.post('http://127.0.0.1:8000/api/v1/memory/recall', json={
    'query': '赵七',
    'filters': {},
    'limit': 10,
    'namespace': 'test_recall_3',
    'agent_id': '',
}, headers=h, timeout=30)
print('Recall status:', rr2.status_code)
data_r2 = rr2.json()
print('Results:', len(data_r2.get('memcubes', [])))
