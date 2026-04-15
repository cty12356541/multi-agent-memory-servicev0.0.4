"""
API Debug & Test Script
"""

import asyncio
import httpx
import json

async def test_api():
    base_url = "http://localhost:8000"
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        # Test 1: Check if service is up
        print("=" * 50)
        print("Test 1: Root endpoint")
        print("=" * 50)
        try:
            r = await client.get(base_url + "/")
            print(f"Status: {r.status_code}")
            if r.status_code == 200:
                print(f"OK! {list(r.json().keys())}")
            else:
                print(f"Error: {r.text}")
        except Exception as e:
            print(f"Error: {e}")
        
        # Test 2: Check API docs
        print("\n" + "=" * 50)
        print("Test 2: OpenAPI spec")
        print("=" * 50)
        try:
            r = await client.get(base_url + "/openapi.json")
            print(f"Status: {r.status_code}")
            if r.status_code == 200:
                spec = r.json()
                print(f"Title: {spec.get('info', {}).get('title')}")
                print(f"Paths: {list(spec.get('paths', {}).keys())[:10]}")
        except Exception as e:
            print(f"Error: {e}")
        
        # Test 3: Try query memory
        print("\n" + "=" * 50)
        print("Test 3: POST /api/v1/memory")
        print("=" * 50)
        payload = {
            "namespace": "test/api",
            "agent_id": "test_agent",
            "query": "hello"
        }
        try:
            r = await client.post(base_url + "/api/v1/memory", json=payload)
            print(f"Status: {r.status_code}")
            if r.status_code == 200:
                data = r.json()
                print(f"Success: {data.get('success')}")
                print(f"Content: {str(data.get('content', ''))[:100]}")
            else:
                print(f"Error: {r.text}")
        except Exception as e:
            print(f"Error: {e}")
        
        # Test 4: Try write memory
        print("\n" + "=" * 50)
        print("Test 4: POST /api/v1/memory/write")
        print("=" * 50)
        payload = {
            "namespace": "test/api",
            "agent_id": "test_agent",
            "content": "Test memory content"
        }
        try:
            r = await client.post(base_url + "/api/v1/memory/write", json=payload)
            print(f"Status: {r.status_code}")
            if r.status_code == 200:
                data = r.json()
                print(f"Response: {json.dumps(data, indent=2)[:200]}")
            else:
                print(f"Error: {r.text}")
        except Exception as e:
            print(f"Error: {e}")
        
        # Test 5: Try chat query
        print("\n" + "=" * 50)
        print("Test 5: POST /api/v1/chat/query")
        print("=" * 50)
        payload = {
            "request": "what is my favorite color?",
            "agent_name": "test_agent"
        }
        try:
            r = await client.post(base_url + "/api/v1/chat/query", json=payload)
            print(f"Status: {r.status_code}")
            if r.status_code == 200:
                data = r.json()
                print(f"Content: {str(data.get('answer', ''))[:100]}")
            else:
                print(f"Error: {r.text}")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_api())