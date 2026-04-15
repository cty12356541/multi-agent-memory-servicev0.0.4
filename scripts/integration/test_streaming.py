"""测试流式输出接口"""
import httpx
import json
import sys

BASE_URL = "http://127.0.0.1:8000"

def test_streaming():
    print("=" * 60)
    print("流式输出接口测试")
    print("=" * 60)
    
    # 测试数据 - 使用内部token认证
    test_request = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",  # 内部token，从auth_store获取
        "request": "请记住：测试用户的邮箱是test@example.com，电话是138-0000-1111",
        "workspace_id": "test-workspace",
        "session_id": "test-session",
        "write_back": True,
        "dry_run": False,
    }
    
    print(f"\n请求内容: {test_request['request']}")
    print(f"请求地址: {BASE_URL}/api/v1/memory/extended/stream")
    print("\n" + "-" * 60)
    
    try:
        with httpx.Client(base_url=BASE_URL, timeout=120.0) as client:
            with client.stream(
                "POST",
                "/api/v1/memory/extended/stream",
                json=test_request,
                headers={"Accept": "text/event-stream"}
            ) as response:
                print(f"响应状态: {response.status_code}")
                print(f"内容类型: {response.headers.get('content-type', 'unknown')}")
                print("\n接收到的流式事件:\n")
                
                event_count = 0
                final_response = None
                
                for line in response.iter_lines():
                    if not line:
                        continue
                    
                    # SSE 格式: data: {...}
                    if line.startswith("data: "):
                        event_count += 1
                        json_str = line[6:]  # 去掉 "data: " 前缀
                        
                        try:
                            event = json.loads(json_str)
                            event_type = event.get("event", "unknown")
                            
                            if event_type == "phase":
                                print(f"  [{event_count}] 📍 阶段: {event.get('name', 'unknown')}")
                                if event.get('data'):
                                    print(f"       数据: {event['data']}")
                            
                            elif event_type == "answer":
                                text = event.get("text", "")
                                print(f"  [{event_count}] 💬 答案增量: {text[:50]}...")
                            
                            elif event_type == "ping":
                                print(f"  [{event_count}] 💓 心跳")
                            
                            elif event_type == "final":
                                final_response = event.get("response")
                                print(f"  [{event_count}] ✅ 最终结果")
                                if final_response:
                                    print(f"       请求ID: {final_response.get('request_id')}")
                                    print(f"       请求类型: {final_response.get('execution_details', {}).get('request_type')}")
                                    print(f"       答案: {final_response.get('answer', '')[:100]}...")
                            
                            elif event_type == "error":
                                print(f"  [{event_count}] ❌ 错误: {event.get('detail')}")
                            
                            else:
                                print(f"  [{event_count}] 📦 未知事件: {event_type}")
                                
                        except json.JSONDecodeError as e:
                            print(f"  [{event_count}] ⚠️ JSON解析错误: {e}")
                            print(f"       原始数据: {json_str[:100]}")
                
                print(f"\n" + "-" * 60)
                print(f"总共接收到 {event_count} 个事件")
                
                if final_response:
                    print("\n✅ 流式输出测试成功!")
                    return True
                else:
                    print("\n⚠️ 未收到最终结果")
                    return False
                    
    except httpx.ConnectError as e:
        print(f"\n❌ 连接错误: {e}")
        print("请确保后端服务已启动 (python -m app.main)")
        return False
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_streaming()
    sys.exit(0 if success else 1)
