"""测试基础API是否正常"""
import httpx
import json

BASE_URL = "http://127.0.0.1:8000"

def test_health():
    """测试健康检查"""
    print("=" * 60)
    print("1. 健康检查测试")
    print("=" * 60)
    
    try:
        resp = httpx.get(f"{BASE_URL}/api/v1/health", timeout=10.0)
        print(f"状态码: {resp.status_code}")
        print(f"响应: {resp.json()}")
        return resp.status_code == 200
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_memory_basic():
    """测试基础记忆接口"""
    print("\n" + "=" * 60)
    print("2. 基础记忆接口测试")
    print("=" * 60)
    
    test_request = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "request": "请记住：测试用户的邮箱是test@example.com",
    }
    
    try:
        resp = httpx.post(
            f"{BASE_URL}/api/v1/memory",
            json=test_request,
            timeout=120.0
        )
        print(f"状态码: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"请求ID: {data.get('request_id')}")
            print(f"答案: {data.get('answer', '')[:100]}...")
            return True
        else:
            print(f"错误: {resp.text[:500]}")
            return False
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_memory_extended():
    """测试扩展记忆接口"""
    print("\n" + "=" * 60)
    print("3. 扩展记忆接口测试")
    print("=" * 60)
    
    test_request = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "request": "请记住：测试用户的邮箱是test2@example.com",
        "workspace_id": "test-workspace",
        "write_back": True,
        "dry_run": False,
    }
    
    try:
        resp = httpx.post(
            f"{BASE_URL}/api/v1/memory/extended",
            json=test_request,
            timeout=120.0
        )
        print(f"状态码: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            print(f"请求ID: {data.get('request_id')}")
            print(f"请求类型: {data.get('execution_details', {}).get('request_type')}")
            print(f"答案: {data.get('answer', '')[:100]}...")
            return True
        else:
            print(f"错误: {resp.text[:500]}")
            return False
    except Exception as e:
        print(f"错误: {e}")
        return False

if __name__ == "__main__":
    results = []
    results.append(("健康检查", test_health()))
    results.append(("基础记忆", test_memory_basic()))
    results.append(("扩展记忆", test_memory_extended()))
    
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    for name, ok in results:
        status = "✅ 通过" if ok else "❌ 失败"
        print(f"  {name}: {status}")
