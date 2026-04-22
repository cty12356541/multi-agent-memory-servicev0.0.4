"""Quick HTTP recall timing test."""
import asyncio, time, httpx

async def main():
    client = httpx.AsyncClient(base_url="http://localhost:8000", timeout=300)
    
    # Auth
    r = await client.post("/api/v1/auth/login", json={"username": "e2e_tester", "password": "TestPass123!"})
    token = r.json()["tokens"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    
    # Write one memory to warm up the write path
    print("Writing warmup memory...")
    t0 = time.perf_counter()
    r = await client.post("/api/v1/memory/write", json={
        "content": "一号产线PLC系统扫描周期是8毫秒，由西门子S7-1500控制器执行",
        "namespace": "timing-v6",
        "agent_id": "test-agent",
    }, headers=h)
    print(f"Write: {(time.perf_counter()-t0)*1000:.0f}ms, status={r.status_code}")
    
    # Multiple recalls
    query = "一号产线PLC系统扫描周期是多少"
    times = []
    for i in range(5):
        t0 = time.perf_counter()
        r = await client.post("/api/v1/memory/recall", json={
            "query": query, "namespace": "timing-v6", "agent_id": "test-agent", "limit": 5,
        }, headers=h)
        ms = (time.perf_counter() - t0) * 1000
        data = r.json()
        total = data.get("total", len(data.get("results", [])))
        times.append(ms)
        print(f"Recall #{i+1}: {ms:.0f}ms, results={total}")
    
    print(f"\n  Min: {min(times):.0f}ms | Max: {max(times):.0f}ms | Avg: {sum(times)/len(times):.0f}ms")
    print(f"  Cold→Warm speedup: {times[0]/max(times[-1],1):.1f}x")
    
    await client.aclose()

asyncio.run(main())
