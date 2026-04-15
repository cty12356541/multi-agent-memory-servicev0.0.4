"""
测试明确的写入指令
使用更明确的中文表达来测试写入功能
"""
import requests


# 服务端点
BASE_URL = "http://localhost:8000/api/v1"


def test_explicit_write_requests():
    """测试使用明确写入指令的请求"""
    print("=== 测试明确的写入指令 ===\n")
    
    # 测试不同的明确写入表达方式
    test_requests = [
        {
            "name": "使用'请写入'",
            "request": "请写入：这是一个测试，项目采用微服务架构",
            "description": "使用明确的'请写入'指令"
        },
        {
            "name": "使用'存储'",  
            "request": "存储以下信息：技术栈选择Python和React",
            "description": "使用'存储'指令"
        },
        {
            "name": "使用'保存'",
            "request": "保存到记忆：开发计划第一阶段完成认证模块",
            "description": "使用'保存'指令"
        },
        {
            "name": "使用'记录'",
            "request": "记录：重要决策，API网关使用Kong",
            "description": "使用'记录'指令"
        },
        {
            "name": "使用'dry_run:false'",
            "request": "写入：测试数据，前端框架选择Vue.js",
            "dry_run": False,
            "description": "明确设置dry_run为false"
        }
    ]
    
    for i, test in enumerate(test_requests, 1):
        print(f"测试{i}: {test['name']}")
        print(f"描述: {test['description']}")
        print(f"请求: {test['request']}")
        
        request_data = {
            "agent_name": "write-test-agent",
            "token_key": "tk_rw",
            "request": test['request'],
            "write_back": True,
        }
        
        # 如果有dry_run参数，添加到请求中
        if 'dry_run' in test:
            request_data['dry_run'] = test['dry_run']
        
        try:
            response = requests.post(
                f"{BASE_URL}/memory/extended",
                json=request_data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                print(f"✅ 请求成功")
                print(f"   请求ID: {result.get('request_id', 'N/A')}")
                
                # 检查是否有写入结果
                write_results = result.get('write_results', [])
                if write_results:
                    print(f"   ✅ 写入结果: {len(write_results)} 个")
                    for wr in write_results:
                        print(f"     - 目标: {wr.get('target', 'N/A')}")
                        print(f"       状态: {wr.get('status', 'N/A')}")
                        if wr.get('summary'):
                            print(f"       说明: {wr.get('summary', 'N/A')}")
                else:
                    print(f"   ⚠️ 没有写入结果")
                
                # 显示回答
                answer = result.get('answer', '')
                if answer:
                    print(f"   回答: {answer[:200]}...")
                    
            else:
                print(f"❌ 请求失败: {response.status_code}")
                print(f"   响应: {response.text[:200]}")
                
        except Exception as e:
            print(f"❌ 请求异常: {e}")
        
        print()


def test_write_with_context():
    """测试带上下文的写入"""
    print("=== 测试带上下文的写入 ===\n")
    
    context_requests = [
        {
            "name": "写入工作空间信息",
            "request": "请写入：项目Alpha决定使用Docker进行容器化部署",
            "workspace_id": "project-alpha",
            "team_id": "dev-team"
        },
        {
            "name": "写入团队决策",
            "request": "记录团队决策：每周一举行技术评审会议",
            "workspace_id": "project-alpha", 
            "team_id": "management-team"
        }
    ]
    
    for i, test in enumerate(context_requests, 1):
        print(f"测试{i}: {test['name']}")
        print(f"请求: {test['request']}")
        print(f"工作空间: {test['workspace_id']}")
        print(f"团队: {test['team_id']}")
        
        try:
            response = requests.post(
                f"{BASE_URL}/memory/extended",
                json={
                    "agent_name": "context-test-agent",
                    "token_key": "tk_rw",
                    "request": test['request'],
                    "workspace_id": test['workspace_id'],
                    "team_id": test['team_id'],
                    "write_back": True,
                },
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                print(f"✅ 请求成功")
                
                write_results = result.get('write_results', [])
                if write_results:
                    print(f"   ✅ 写入成功: {len(write_results)} 个结果")
                    for wr in write_results:
                        print(f"     - {wr.get('target')}: {wr.get('status')}")
                else:
                    print(f"   ⚠️ 没有写入结果")
                    
            else:
                print(f"❌ 请求失败: {response.status_code}")
                
        except Exception as e:
            print(f"❌ 请求异常: {e}")
        
        print()


def test_query_written_data():
    """查询刚才写入的数据"""
    print("=== 查询写入的数据 ===\n")
    
    query_tests = [
        {
            "name": "查询容器化决策",
            "request": "我们项目Alpha的容器化部署方案是什么？",
            "workspace_id": "project-alpha"
        },
        {
            "name": "查询团队会议安排",
            "request": "management团队的会议安排是怎样的？",
            "workspace_id": "project-alpha"
        }
    ]
    
    for i, test in enumerate(query_tests, 1):
        print(f"测试{i}: {test['name']}")
        print(f"问题: {test['request']}")
        
        try:
            response = requests.post(
                f"{BASE_URL}/memory/extended",
                json={
                    "agent_name": "context-test-agent",
                    "token_key": "tk_read",
                    "request": test['request'],
                    "workspace_id": test['workspace_id'],
                },
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                print(f"✅ 查询成功")
                
                memory_blocks = result.get('memory_blocks', [])
                if memory_blocks:
                    print(f"   ✅ 找到 {len(memory_blocks)} 个记忆块")
                    for block in memory_blocks[:2]:
                        print(f"     - {block.get('title', 'N/A')}")
                        print(f"       类型: {block.get('memory_type', 'N/A')}")
                        print(f"       内容: {block.get('content', 'N/A')[:100]}...")
                else:
                    print(f"   ℹ️ 未找到相关记忆")
                    
            else:
                print(f"❌ 查询失败: {response.status_code}")
                
        except Exception as e:
            print(f"❌ 查询异常: {e}")
        
        print()


def main():
    """主测试函数"""
    print("🧪 测试明确的写入指令\n")
    print("=" * 60)
    
    try:
        # 测试明确的写入指令
        test_explicit_write_requests()
        
        print("=" * 60)
        
        # 测试带上下文的写入
        test_write_with_context()
        
        print("=" * 60)
        
        # 查询写入的数据
        test_query_written_data()
        
        print("=" * 60)
        print("🎉 测试完成！")
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
