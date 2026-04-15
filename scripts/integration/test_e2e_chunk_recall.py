"""
端到端测试：长信息拆分录入 + 多轮查询召回
"""
import requests
import json
import time
import sys

BASE_URL = "http://localhost:8001/api/v1"

LONG_WRITE = (
    "请记住李总的个人信息："
    "李总，姓名李明辉，今年42岁，职位是技术总监，所在部门是研发中心。"
    "他的手机号是13800138001，邮箱是limh@techcorp.cn。"
    "李总毕业于清华大学计算机系，已婚，有两个孩子。"
    "他住在北京市海淀区中关村大街1号。"
    "李总喜欢打高尔夫和阅读科幻小说。"
    "他的生日是3月15日。"
)

QUERY_CASES = [
    {"query": "李明辉是谁", "expect_keywords": ["李明辉", "技术总监"]},
    {"query": "李总的手机号是多少", "expect_keywords": ["13800138001"]},
    {"query": "李总的邮箱", "expect_keywords": ["limh@techcorp.cn"]},
    {"query": "李总是什么职位", "expect_keywords": ["技术总监", "研发中心"]},
    {"query": "李总的学历", "expect_keywords": ["清华大学", "计算机"]},
    {"query": "李总的家庭情况", "expect_keywords": ["已婚", "孩子"]},
    {"query": "李总住在哪里", "expect_keywords": ["北京", "海淀"]},
    {"query": "李总有什么爱好", "expect_keywords": ["高尔夫", "科幻"]},
    {"query": "李总的生日", "expect_keywords": ["3月15"]},
    {"query": "李明辉今年多大", "expect_keywords": ["42"]},
]


def call_api(request_text, agent_name="test_agent", token_key="tk_rw"):
    payload = {
        "agent_name": agent_name,
        "token_key": token_key,
        "request": request_text,
        "workspace_id": "default",
        "session_id": "test-e2e-session",
    }
    try:
        resp = requests.post(
            f"{BASE_URL}/memory/extended",
            json=payload,
            timeout=120,
        )
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}", "detail": resp.text[:500]}
        return resp.json()
    except requests.exceptions.Timeout:
        return {"error": "TIMEOUT", "detail": "Request timed out (>120s)"}
    except Exception as e:
        return {"error": "CONNECTION", "detail": str(e)}


def main():
    print("=" * 60)
    print("端到端测试：长信息拆分录入 + 多轮查询召回")
    print("=" * 60)

    # --- Step 1: 写入长信息 ---
    print("\n[Step 1] 写入长信息（李总个人信息）")
    print(f"  请求长度: {len(LONG_WRITE)} 字符")
    print(f"  请求内容: {LONG_WRITE[:80]}...")

    write_result = call_api(LONG_WRITE)

    if "error" in write_result:
        print(f"  ❌ 写入失败: {write_result['error']}")
        print(f"     详情: {write_result['detail']}")
        sys.exit(1)

    print(f"  ✅ 写入成功")
    print(f"  Request ID: {write_result.get('request_id', 'N/A')}")
    print(f"  Answer: {write_result.get('answer', 'N/A')[:200]}")

    writes = write_result.get("writes", [])
    print(f"  写入操作数: {len(writes)}")
    for w in writes:
        print(f"    - {w.get('target', '?')}: {w.get('status', '?')} | {w.get('summary', '')}")

    trace = write_result.get("trace", {})
    print(f"  LLM路由: {trace.get('llm_route', 'N/A')}")
    print(f"  降级信息: {trace.get('degradation_info', [])}")
    print(f"  耗时: {trace.get('duration_ms', 'N/A')}ms")
    print(f"  规划理由: {trace.get('degradation_reasons', [])}")

    exec_details = write_result.get("execution_details", {})
    plan_reasoning = exec_details.get("plan_reasoning", "")
    if plan_reasoning:
        print(f"  执行计划理由: {plan_reasoning[:300]}")

    if not writes:
        print("\n  ⚠️ 没有实际写入操作，检查是否 fallback 或 dry_run")

    # 等待数据落库
    print("\n  等待 3 秒确保数据落库...")
    time.sleep(3)

    # --- Step 2: 多轮查询测试 ---
    print("\n" + "=" * 60)
    print("[Step 2] 多轮查询召回测试")
    print("=" * 60)

    passed = 0
    failed = 0

    for i, case in enumerate(QUERY_CASES, 1):
        query = case["query"]
        expect = case["expect_keywords"]
        print(f"\n--- 查询 {i}/{len(QUERY_CASES)}: {query} ---")
        print(f"  期望关键词: {expect}")

        result = call_api(query)

        if "error" in result:
            print(f"  ❌ 请求失败: {result['error']} - {result['detail'][:200]}")
            failed += 1
            continue

        answer = result.get("answer", "")
        blocks = result.get("memory_blocks", [])
        trace_info = result.get("trace", {})

        print(f"  Answer: {answer[:300]}")
        print(f"  召回块数: {len(blocks)}")

        for b in blocks[:5]:
            content = b.get("content", "")
            mtype = b.get("memory_type", "?")
            title = b.get("title", "")
            print(f"    [{mtype}] {title}: {content[:120]}")

        print(f"  LLM路由: {trace_info.get('llm_route', 'N/A')}")
        print(f"  降级: {trace_info.get('degradation_info', [])}")
        print(f"  耗时: {trace_info.get('duration_ms', 'N/A')}ms")

        full_text = (answer + " " + " ".join(b.get("content", "") for b in blocks)).lower()
        matched = [kw for kw in expect if kw.lower() in full_text]
        missing = [kw for kw in expect if kw.lower() not in full_text]

        if matched:
            print(f"  ✅ 命中关键词: {matched}")
        if missing:
            print(f"  ⚠️ 未命中关键词: {missing}")

        if len(matched) >= len(expect) // 2 + 1:
            print(f"  🟢 判定: 通过 (命中 {len(matched)}/{len(expect)})")
            passed += 1
        else:
            print(f"  🔴 判定: 失败 (命中 {len(matched)}/{len(expect)})")
            failed += 1

    # --- 汇总 ---
    print("\n" + "=" * 60)
    print(f"测试汇总: 通过 {passed}/{passed + failed}, 失败 {failed}")
    print("=" * 60)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
