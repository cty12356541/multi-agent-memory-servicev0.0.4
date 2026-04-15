"""Quick test"""
import asyncio
import httpx

async def test():
    async with httpx.AsyncClient(timeout=30.0) as client:
        # Root
        r = await client.get("http://localhost:8006/")
        print(f"Root: {r.status_code}")
        
        # Query
        r = await client.post("http://localhost:8004/api/v1/memory", json={
            "namespace": "test",
            "agent_id": "test",
            "query": "hello"
        })
        print(f"Query: {r.status_code}")
        if r.status_code != 200:
            print(f"Error: {r.text}")

asyncio.run(test())