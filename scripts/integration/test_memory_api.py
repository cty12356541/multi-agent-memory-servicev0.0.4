import requests
import json
import time

BASE_URL = "http://localhost:8000/api/v1"

def print_section(title):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)

def test_write_and_recall():
    print_section("测试：录入信息 -> 召回验证")

    test_cases = [
        {
            "name": "个人基本信息",
            "content": "我叫张三，男，28岁，软件工程师，住在上海浦东"
        },
        {
            "name": "兴趣爱好",
            "content": "我喜欢打篮球、跑步和游泳，每周末都会去健身房锻炼"
        },
        {
            "name": "工作经历",
            "content": "我在字节跳动工作3年，担任后端开发工程师，主要使用Python和Go语言"
        },
        {
            "name": "紧急联系信息",
            "content": "我老婆叫李梅，电话是13812345678，我们结婚2年了"
        },
        {
            "name": "旅行记忆",
            "content": "2024年3月我和家人去日本东京旅游了一周，印象最深刻的是在浅草寺祈福"
        }
    ]

    for i, test in enumerate(test_cases, 1):
        print(f"\n【测试 {i}】{test['name']}")
        print(f"  录入内容: {test['content']}")

        print("  Step 1: 写入记忆...")
        write_payload = {
            "agent_name": "test-agent",
            "token_key": "tk_rw",
            "request": test['content']
        }

        try:
            resp = requests.post(f"{BASE_URL}/memory", json=write_payload, timeout=60)
            if resp.status_code == 200:
                result = resp.json()
                print(f"  ✓ 写入成功")
                if 'answer' in result:
                    print(f"     回答: {result['answer'][:100]}...")
                if 'memory_written' in result:
                    print(f"     写入条数: {result.get('memory_written', 'N/A')}")
            else:
                print(f"  ✗ 写入失败: HTTP {resp.status_code} - {resp.text[:200]}")
                continue
        except Exception as e:
            print(f"  ✗ 请求异常: {e}")
            continue

        time.sleep(1)

    print_section("测试：直接查询验证")
    print("\n查询关键词: '张三'")
    query_payload = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "request": "张三"
    }

    try:
        resp = requests.post(f"{BASE_URL}/memory", json=query_payload, timeout=60)
        if resp.status_code == 200:
            result = resp.json()
            print(f"✓ 查询成功")
            if 'answer' in result:
                print(f"  回答: {result['answer'][:200]}...")
            if 'memory_recalled' in result:
                print(f"  召回条数: {result.get('memory_recalled', 'N/A')}")
        else:
            print(f"✗ 查询失败: HTTP {resp.status_code}")
            print(f"  响应: {resp.text[:200]}")
    except Exception as e:
        print(f"✗ 查询异常: {e}")

    print_section("测试：自然语言查询")
    print("\n查询: '我叫谁？我老婆叫什么？'")
    nl_payload = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "request": "我叫谁？我老婆叫什么？"
    }

    try:
        resp = requests.post(f"{BASE_URL}/memory", json=nl_payload, timeout=60)
        if resp.status_code == 200:
            result = resp.json()
            print(f"✓ 查询成功")
            if 'answer' in result:
                print(f"  回答: {result['answer'][:300]}...")
            if 'memory_recalled' in result:
                print(f"  召回条数: {result.get('memory_recalled', 'N/A')}")
        else:
            print(f"✗ 查询失败: HTTP {resp.status_code}")
            print(f"  响应: {resp.text[:300]}")
    except Exception as e:
        print(f"✗ 查询异常: {e}")

    print_section("测试：查询工作经历")
    print("\n查询: '我在哪里工作？用什么语言开发？'")
    nl_payload = {
        "agent_name": "test-agent",
        "token_key": "tk_rw",
        "request": "我在哪里工作？用什么语言开发？"
    }

    try:
        resp = requests.post(f"{BASE_URL}/memory", json=nl_payload, timeout=60)
        if resp.status_code == 200:
            result = resp.json()
            print(f"✓ 查询成功")
            if 'answer' in result:
                print(f"  回答: {result['answer'][:300]}...")
        else:
            print(f"✗ 查询失败: HTTP {resp.status_code}")
            print(f"  响应: {resp.text[:300]}")
    except Exception as e:
        print(f"✗ 查询异常: {e}")

if __name__ == "__main__":
    print("Memory Service API 测试")
    print(f"目标地址: {BASE_URL}")

    try:
        health = requests.get(f"{BASE_URL}/health", timeout=5)
        print(f"✓ 服务健康状态: {health.status_code}")
    except Exception as e:
        print(f"✗ 服务不可用: {e}")
        exit(1)

    test_write_and_recall()

    print_section("测试完成")
    print("所有测试用例执行完毕！")