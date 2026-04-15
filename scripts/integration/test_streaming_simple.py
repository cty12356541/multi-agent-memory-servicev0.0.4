"""简化版流式输出测试"""
import httpx
import json

BASE_URL = "http://127.0.0.1:8000"

def test_streaming():
    print("=" * 60)
    print("流式输出接口测试")
    print("=" * 60)
    
    # 测试数据
    test_request = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "request": "请记住：测试用户的邮箱是test@example.com",
        "workspace_id": "test-workspace",
        "write_back": True,
        "dry_run": False,
    }
    
    print(f"\n请求: {test_request['request']}")
    print(f"URL: {BASE_URL}/api/v1/memory/extended/stream\n")
    print("-" * 60)
    
    try:
        client = httpx.Client(base_url=BASE_URL, timeout=120.0)
        
        # 使用stream方法
        with client.stream(
            "POST",
            "/api/v1/memory/extended/stream",
            json=test_request,
        ) as response:
            print(f"状态码: {response.status_code}")
            print(f"Content-Type: {response.headers.get('content-type')}")
            print()
            
            if response.status_code != 200:
                body = response.read()
                print(f"错误响应: {body.decode()[:500]}")
                return False
            
            print("接收事件流:\n")
            event_count = 0
            
            # 读取SSE流
            buffer = ""
            for chunk in response.iter_text():
                buffer += chunk
                
                # 处理完整的SSE行
                while '\n\n' in buffer:
                    block, buffer = buffer.split('\n\n', 1)
                    
                    for line in block.split('\n'):
                        if line.startswith('data: '):
                            event_count += 1
                            data = line[6:]
                            
                            try:
                                event = json.loads(data)
                                event_type = event.get('event', 'unknown')
                                
                                if event_type == 'phase':
                                    print(f"  [{event_count}] 📍 阶段: {event.get('name')}")
                                elif event_type == 'answer':
                                    text = event.get('text', '')
                                    print(f"  [{event_count}] 💬 答案: {text[:60]}...")
                                elif event_type == 'final':
                                    print(f"  [{event_count}] ✅ 完成")
                                    resp = event.get('response', {})
                                    print(f"       请求ID: {resp.get('request_id')}")
                                    print(f"       答案: {resp.get('answer', '')[:80]}...")
                                elif event_type == 'error':
                                    print(f"  [{event_count}] ❌ 错误: {event.get('detail')}")
                                elif event_type == 'ping':
                                    print(f"  [{event_count}] 💓 心跳")
                                else:
                                    print(f"  [{event_count}] 📦 {event_type}: {str(event)[:80]}")
                            except json.JSONDecodeError:
                                print(f"  [{event_count}] ⚠️ 解析失败: {data[:80]}")
            
            print(f"\n{'-' * 60}")
            print(f"共 {event_count} 个事件")
            return True
            
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_streaming()
