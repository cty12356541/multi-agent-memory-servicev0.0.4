import asyncio
import aiohttp
import time
import json
from typing import List, Dict, Any

BASE_URL = "https://open.bigmodel.cn/api/paas/v4"

MODELS = [
    "glm-4.7-flash",
    "glm-4-flash",
    "glm-4-airx",
]

TEST_PROMPT = "请介绍一下自己，用一句话回答"


async def test_model_speed(api_key: str, model: str) -> Dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": TEST_PROMPT}],
        "max_tokens": 100,
        "stream": True,
    }

    url = f"{BASE_URL}/chat/completions"
    start_time = time.time()
    first_token_time = None
    total_tokens = 0

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=60) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    return {
                        "model": model,
                        "status": "error",
                        "error": f"HTTP {resp.status}: {error_text[:200]}",
                        "time_ms": 0,
                        "tokens_per_sec": 0,
                    }

                async for line in resp.content:
                    line = line.decode("utf-8").strip()
                    if not line or line == "data: [DONE]":
                        continue
                    if line.startswith("data: "):
                        line = line[6:]
                    try:
                        chunk_data = json.loads(line)
                        delta = chunk_data.get("choices", [{}])[0].get("delta", {})
                        content = delta.get("content", "") if isinstance(delta, dict) else ""
                        if content:
                            if first_token_time is None:
                                first_token_time = time.time()
                            total_tokens += len(content)
                    except json.JSONDecodeError:
                        continue

        end_time = time.time()
        elapsed = (end_time - start_time) * 1000

        if first_token_time:
            ttft = (first_token_time - start_time) * 1000
        else:
            ttft = elapsed

        tokens_per_sec = (total_tokens / (elapsed / 1000)) if elapsed > 0 else 0

        return {
            "model": model,
            "status": "success",
            "time_ms": round(elapsed, 1),
            "ttft_ms": round(ttft, 1),
            "tokens_per_sec": round(tokens_per_sec, 1) if tokens_per_sec < 10000 else tokens_per_sec,
            "total_tokens": total_tokens,
        }

    except asyncio.TimeoutError:
        return {
            "model": model,
            "status": "error",
            "error": "Request timeout",
            "time_ms": 60000,
            "tokens_per_sec": 0,
        }
    except Exception as e:
        return {
            "model": model,
            "status": "error",
            "error": str(e)[:100],
            "time_ms": 0,
            "tokens_per_sec": 0,
        }


async def main():
    import sys

    api_key = sys.argv[1] if len(sys.argv) > 1 else None
    if not api_key:
        print("Usage: python test_bigmodel_speed.py <API_KEY>")
        print("       Set LLM_API_KEY env var to skip passing it as argument")
        api_key = input("Please enter your BigModel API key: ").strip()

    print(f"\n{'='*60}")
    print(f"BigModel (智谱AI) 速度对比测试")
    print(f"{'='*60}")
    print(f"测试提示: {TEST_PROMPT}")
    print(f"{'='*60}\n")

    results = []
    for model in MODELS:
        print(f"测试 {model}...")
        result = await test_model_speed(api_key, model)
        results.append(result)

        if result["status"] == "success":
            print(f"  ✓ 耗时: {result['time_ms']}ms | TTFT: {result['ttft_ms']}ms | 速度: {result['tokens_per_sec']} tokens/s")
        else:
            print(f"  ✗ 错误: {result.get('error', 'Unknown error')}")
        print()

    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")
    print(f"{'模型':<20} {'状态':<10} {'总耗时':<12} {'TTFT':<12} {'速度(tokens/s)':<15}")
    print("-" * 60)

    success_results = [r for r in results if r["status"] == "success"]
    for r in sorted(success_results, key=lambda x: x["time_ms"]):
        print(f"{r['model']:<20} {'✓':<10} {r['time_ms']:<12} {r['ttft_ms']:<12} {r['tokens_per_sec']:<15}")

    if success_results:
        fastest = min(success_results, key=lambda x: x["time_ms"])
        print(f"\n🏆 最快模型: {fastest['model']} ({fastest['time_ms']}ms)")
        print(f"   推荐用于需要极速响应的场景")

    if error_results := [r for r in results if r["status"] == "error"]:
        print(f"\n❌ 失败的模型:")
        for r in error_results:
            print(f"   - {r['model']}: {r.get('error', 'Unknown')}")


if __name__ == "__main__":
    asyncio.run(main())
