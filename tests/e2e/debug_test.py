"""
Debug test - 直接测试 HTTP API
"""

import asyncio
import httpx

async def test():
    base_url = "http://localhost:8000"
    
    # 列出所有可用端点
    async with httpx.AsyncClient() as client:
        # 1. Root
        print("1. Root /")
        r = await client.get(f"{base_url}/")
        print(f"   Status: {r.status_code}")
        if r.status_code == 200:
            print(f"   Response: {r.json()}")
        
        # 2. Health
        print("\n2. Health /health")
        r = await client.get(f"{base_url}/health")
        print(f"   Status: {r.status_code}")
        
        # 3. Docs
        print("\n3. Docs /docs")
        r = await client.get(f"{base_url}/docs")
        print(f"   Status: {r.status_code}")
        
        # 4. 尝试写入
        print("\n4. Write /api/v1/memory/write")
        payload = {
            "namespace": "test/debug",
            "agent_id": "debug",
            "content": "Test content",
        }
        r = await client.post(f"{base_url}/api/v1/memory/write", json=payload)
        print(f"   Status: {r.status_code}")
        if r.status_code != 200:
            print(f"   Error: {r.text[:200]}")
        
        # 5. 尝试查询
        print("\n5. Query /api/v1/memory")
        payload = {
            "namespace": "test/debug",
            "agent_id": "debug",
            "query": "test query",
        }
        r = await client.post(f"{base_url}/api/v1/memory", json=payload)
        print(f"   Status: {r.status_code}")
        if r.status_code != 200:
            print(f"   Error: {r.text[:200]}")

asyncio.run(test())