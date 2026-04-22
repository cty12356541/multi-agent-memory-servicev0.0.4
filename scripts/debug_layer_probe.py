"""Debug single-layer recall probes for a specific query."""
import asyncio
import httpx
import sys

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

QUERY = "UR10e协作机器人力控灵敏度"
NAMESPACE = "timing-v6"
AGENT_ID = "test-agent"
BASE_URL = "http://localhost:8000"


async def main():
    client = httpx.AsyncClient(base_url=BASE_URL, timeout=120)
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": "e2e_tester", "password": "TestPass123!"},
    )
    token = r.json()["tokens"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    print(f"Query: {QUERY}\n")

    # Full recall
    r = await client.post(
        "/api/v1/memory/recall",
        json={"query": QUERY, "namespace": NAMESPACE, "agent_id": AGENT_ID, "limit": 5},
        headers=headers,
    )
    data = r.json()
    print(f"Full recall: {data['total']} results")
    for i, mc in enumerate(data.get("memcubes", [])):
        meta = mc.get("metadata", {})
        layer = meta.get("_layer", meta.get("layer", "?"))
        reason = meta.get("reason", "?")
        score = meta.get("score", "N/A")
        orig = mc.get("content", {}).get("original_text", "")
        print(f"  #{i+1} layer={layer} via={reason} score={score}")
        print(f"     {orig[:100]}")

    print()

    # Single-layer probes
    layers = [
        "short_term",
        "mid_term",
        "long_term_vector",
        "long_term_relational",
        "long_term_graph",
    ]
    for layer in layers:
        r = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": QUERY,
                "namespace": NAMESPACE,
                "agent_id": AGENT_ID,
                "limit": 5,
                "layers": [layer],
            },
            headers=headers,
        )
        data = r.json()
        total = data.get("total", 0)
        reasons = []
        for mc in data.get("memcubes", []):
            m = mc.get("metadata", {})
            reasons.append(f'{m.get("reason", "?")}({m.get("score", "?")})')
        reasons_str = " | ".join(reasons[:3]) if reasons else "(none)"
        print(f"  [{layer:26s}] total={total:2d}  {reasons_str}")

    await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
