"""
端到端测试：详细的流式 API - 展示完整的处理步骤
"""
import requests
import json
import time
import sys
from typing import Dict, Any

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


def call_stream_verbose(request_text, agent_name="test_agent", token_key="tk_rw", timeout=300):
    """调用流式API并打印所有详细事件"""
    payload = {
        "agent_name": agent_name,
        "token_key": token_key,
        "request": request_text,
        "workspace_id": "default",
        "session_id": "test-verbose",
        "response_mode": "agent_friendly",
    }

    try:
        response = requests.post(
            f"{BASE_URL}/memory/extended/stream",
            json=payload,
            stream=True,
            timeout=timeout,
        )

        if response.status_code != 200:
            return {"error": f"HTTP {response.status_code}", "detail": response.text[:500]}

        print("\n" + "=" * 70)
        print("流式事件详情：")
        print("=" * 70)

        final_response = None
        event_count = 0

        for line in response.iter_lines():
            if not line:
                continue
            line = line.decode('utf-8')
            if line.startswith('data: '):
                data = line[6:]
                if data == '[DONE]':
                    print("\n[事件流结束]")
                    break
                
                try:
                    event = json.loads(data)
                    event_count += 1
                    print_event(event)
                    
                    # 直接从 event 中提取 final response
                    if event.get("event") == "final":
                        # final event: {"event": "final", "data": {"response": {...}}}
                        final_data = event.get("data", {})
                        if "response" in final_data:
                            final_response = final_data.get("response", {})
                        else:
                            # 直接是 response 数据
                            final_response = final_data
                    elif event.get("event") == "error":
                        return {
                            "error": "STREAM_ERROR",
                            "detail": event.get("data", {}).get("message", "Unknown error")
                        }
                except json.JSONDecodeError as e:
                    print(f"  ⚠️  JSON解析错误: {e}")
                    print(f"     原始数据: {data[:200]}")
                    continue

        print(f"\n共接收 {event_count} 个事件")
        
        if final_response:
            return final_response
        else:
            return {"error": "INCOMPLETE", "detail": "No final event received"}

    except requests.exceptions.Timeout:
        return {"error": "TIMEOUT", "detail": f"Request timed out (>{timeout}s)"}
    except Exception as e:
        return {"error": "CONNECTION", "detail": str(e)}


def print_event(event: Dict[str, Any]) -> None:
    """美化打印事件"""
    event_type = event.get("event", "?")
    data = event.get("data", event)
    
    if event_type == "phase":
        name = data.get("name", "?")
        meta = data.get("data", {})
        print(f"\n📍 [阶段] {name}")
        if meta:
            for k, v in meta.items():
                print(f"      {k}: {v}")
    
    elif event_type == "answer":
        text = data.get("text", "")
        print(f"✍️  [答案片段] {text}", end="", flush=True)
    
    elif event_type == "llm_chunk":
        text = data.get("text", "")
        print(f"🤖 [LLM] {text}", end="", flush=True)
    
    elif event_type == "log":
        level = data.get("level", "info")
        msg = data.get("message", "")
        icon = {"info": "ℹ️ ", "warning": "⚠️ ", "error": "❌", "debug": "🔍"}.get(level, "📋")
        print(f"\n{icon} [{level.upper()}] {msg}")
    
    elif event_type == "ping":
        ts = data.get("ts", 0)
        print(f"💓 [心跳] {ts:.2f}", end="\r")
    
    elif event_type == "memory_block":
        mtype = data.get("memory_type", "?")
        title = data.get("title", "")[:40]
        content = data.get("content", "")[:60]
        print(f"\n📦 [记忆块] [{mtype}] {title}")
        print(f"      内容: {content}...")
    
    elif event_type == "write_action":
        target = data.get("target", "?")
        status = data.get("status", "?")
        summary = data.get("summary", "")[:60]
        print(f"\n💾 [写入] [{target}] {status}: {summary}")
    
    elif event_type == "final":
        print(f"\n✅ [最终响应]")
        resp = data.get("response", {})
        print(f"      Request ID: {resp.get('request_id', 'N/A')}")
        print(f"      答案长度: {len(resp.get('answer', ''))} 字符")
        print(f"      召回块: {len(resp.get('memory_blocks', []))}")
        print(f"      写入操作: {len(resp.get('writes', []))}")
    
    elif event_type == "error":
        detail = data.get("detail", "Unknown error")
        print(f"\n❌ [错误] {detail}")
    
    else:
        print(f"\n❓ [未知事件] {event_type}")
        print(f"   {json.dumps(data, ensure_ascii=False)[:200]}")


def main():
    print("=" * 70)
    print("详细流式测试：长信息拆分录入")
    print("=" * 70)
    print(f"\n请求内容:")
    print(f"  长度: {len(LONG_WRITE)} 字符")
    print(f"  内容: {LONG_WRITE[:100]}...")

    result = call_stream_verbose(LONG_WRITE)

    print("\n" + "=" * 70)
    print("测试总结")
    print("=" * 70)

    if "error" in result:
        print(f"❌ 测试失败: {result['error']}")
        print(f"   详情: {result['detail']}")
        sys.exit(1)

    writes = result.get("writes", [])
    memory_blocks = result.get("memory_blocks", [])
    trace = result.get("trace", {})

    print(f"✅ 请求处理成功")
    print(f"\n写入操作:")
    for i, w in enumerate(writes[:10], 1):
        print(f"  {i}. [{w.get('target', '?')}] {w.get('status', '?')}: {w.get('summary', '')}")
    if len(writes) > 10:
        print(f"  ... 还有 {len(writes) - 10} 个")

    print(f"\n召回记忆块: {len(memory_blocks)} 个")
    for i, b in enumerate(memory_blocks[:3], 1):
        print(f"  {i}. [{b.get('memory_type', '?')}] {b.get('title', '')[:40]}")

    print(f"\n执行信息:")
    print(f"  LLM路由: {trace.get('llm_route', 'N/A')}")
    print(f"  总耗时: {trace.get('duration_ms', 'N/A')}ms")
    print(f"  降级: {trace.get('degradation_info', [])}")

    if writes:
        print(f"\n🎉 写入成功！可以进行查询测试")
    else:
        print(f"\n⚠️  没有写入操作，检查是否 fallback 或解析失败")


if __name__ == "__main__":
    main()
