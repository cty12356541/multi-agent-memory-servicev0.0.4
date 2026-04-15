import requests
import json

BASE_URL = "http://localhost:8000/api/v1"

print("查看 API 端点...")
resp = requests.get(f"{BASE_URL}/memory/endpoints")
print(f"状态: {resp.status_code}")
print(f"响应: {resp.text[:500]}")

print("\n\n尝试不同的请求格式...")

# 格式1: request 包装
payload1 = {
    "request": {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "content": "我叫张三，男，28岁，软件工程师"
    }
}

resp = requests.post(f"{BASE_URL}/memory", json=payload1)
print(f"\n格式1 (request包装): {resp.status_code}")
print(f"响应: {resp.text[:300]}")

# 格式2: 直接参数
payload2 = {
    "agent_name": "test-agent",
    "token_key": "tk_rw",
    "content": "我叫张三，男，28岁，软件工程师"
}

resp = requests.post(f"{BASE_URL}/memory", json=payload2)
print(f"\n格式2 (直接参数): {resp.status_code}")
print(f"响应: {resp.text[:300]}")