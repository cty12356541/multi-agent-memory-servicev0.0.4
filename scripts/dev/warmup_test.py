"""Quick warm-up: write 1 memory, recall 3 times, report timings."""
import sys, os, asyncio, time, httpx
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

NS = "timing-v7-warmup"

async def main():
    client = httpx.AsyncClient(base_url="http://localhost:8000", timeout=120)

    r = await client.post("/api/v1/auth/login", json={"username": "e2e_tester", "password": "TestPass123!"})
    token = r.json()["tokens"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    print("Auth OK")

    # WRITE
    print("\n=== WRITE (warm up Q4 model) ===")
    t0 = time.perf_counter()
    r = await client.post("/api/v1/memory/write", json={
        "content": "测试车间配备FANUC R-2000iC/210F机器人，额定负载210kg，重复定位精度正负0.3mm，用于卡车车架焊接作业",
        "namespace": NS, "agent_id": "test-agent", "mem_type": "knowledge",
    }, headers=h)
    write_ms = (time.perf_counter() - t0) * 1000
    d = r.json()
    print(f"  success={d.get('success')}  time={write_ms:.0f}ms")

    print("  Waiting 3s for async indexing...")
    await asyncio.sleep(3)

    # RECALL #1 - cold
    print("\n=== RECALL #1 (cold) ===")
    t0 = time.perf_counter()
    r = await client.post("/api/v1/memory/recall", json={
        "query": "焊接车间用什么机器人", "namespace": NS, "agent_id": "test-agent", "limit": 3,
    }, headers=h)
    r1 = (time.perf_counter() - t0) * 1000
    d = r.json()
    print(f"  time={r1:.0f}ms  results={d.get('total', 0)}")
    for mc in d.get("memcubes", [])[:2]:
        orig = mc.get("content", {}).get("original_text", "")[:60]
        print(f"    [{mc.get('type','?')}] {orig}")

    # RECALL #2 - warm (same query)
    print("\n=== RECALL #2 (same query, embedding cached) ===")
    t0 = time.perf_counter()
    r = await client.post("/api/v1/memory/recall", json={
        "query": "焊接车间用什么机器人", "namespace": NS, "agent_id": "test-agent", "limit": 3,
    }, headers=h)
    r2 = (time.perf_counter() - t0) * 1000
    d = r.json()
    print(f"  time={r2:.0f}ms  results={d.get('total', 0)}")

    # RECALL #3 - different query
    print("\n=== RECALL #3 (different query) ===")
    t0 = time.perf_counter()
    r = await client.post("/api/v1/memory/recall", json={
        "query": "机器人负载能力是多少", "namespace": NS, "agent_id": "test-agent", "limit": 3,
    }, headers=h)
    r3 = (time.perf_counter() - t0) * 1000
    d = r.json()
    print(f"  time={r3:.0f}ms  results={d.get('total', 0)}")

    print(f"\n=== SUMMARY ===")
    print(f"  Write:         {write_ms:.0f}ms")
    print(f"  Recall cold:   {r1:.0f}ms")
    print(f"  Recall cached: {r2:.0f}ms")
    print(f"  Recall diff:   {r3:.0f}ms")
    speedup = r1 / max(r2, 1)
    print(f"  Cache speedup: {speedup:.1f}x")

    await client.aclose()

if __name__ == "__main__":
    asyncio.run(main())
