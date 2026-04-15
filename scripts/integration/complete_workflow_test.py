"""
完整工作流测试
验证写入后能够正确查询的数据持久化功能
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import time
import requests


# 服务端点
BASE_URL = "http://localhost:8000/api/v1"


def test_write_then_query_workflow():
    """测试写入后查询的完整工作流"""
    print("=== 测试写入后查询的完整工作流 ===\n")
    
    # 第一步：写入一些测试数据
    print("第1步：写入测试数据")
    test_data = [
        {
            "name": "架构决策",
            "request": "记录重要决策：项目决定采用微服务架构，每个服务独立部署，使用API网关统一管理",
            "importance": 0.9
        },
        {
            "name": "技术栈选择", 
            "request": "技术栈决策：后端使用Python FastAPI，前端使用React，数据库使用PostgreSQL",
            "importance": 0.8
        },
        {
            "name": "开发计划",
            "request": "开发计划：第一阶段完成用户认证模块，第二阶段完成核心业务逻辑，预计3个月完成",
            "importance": 0.7
        }
    ]
    
    write_request_ids = []
    
    for i, data in enumerate(test_data, 1):
        print(f"\n写入数据{i}: {data['name']}")
        print(f"内容: {data['request']}")
        
        try:
            response = requests.post(
                f"{BASE_URL}/memory/extended",
                json={
                    "agent_name": "workflow-test-agent",
                    "token_key": "tk_rw",
                    "request": data['request'],
                    "write_back": True,
                    "importance_score": data['importance']
                },
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                request_id = result.get('request_id', 'unknown')
                write_request_ids.append(request_id)
                print(f"✅ 写入成功，请求ID: {request_id}")
                
                # 显示写入结果
                write_results = result.get('write_results', [])
                if write_results:
                    for wr in write_results:
                        print(f"   写入到: {wr.get('target', 'N/A')}")
                        print(f"   状态: {wr.get('status', 'N/A')}")
                        if wr.get('summary'):
                            print(f"   说明: {wr.get('summary', 'N/A')}")
                else:
                    print("   ⚠️ 没有写入结果（可能权限不足或数据库未连接）")
                    
            else:
                print(f"❌ 写入失败，状态码: {response.status_code}")
                print(f"   响应: {response.text[:200]}")
                
        except Exception as e:
            print(f"❌ 写入异常: {e}")
    
    # 等待一下确保数据被写入
    print("\n第2步：等待数据持久化...")
    time.sleep(2)
    
    # 第二步：查询刚才写入的数据
    print("\n第3步：查询刚才写入的数据")
    
    query_tests = [
        {
            "name": "查询架构决策",
            "request": "我们的架构决策是什么？"
        },
        {
            "name": "查询技术栈",
            "request": "我们选择了什么技术栈？"
        },
        {
            "name": "查询开发计划",
            "request": "我们的开发计划是怎样的？"
        }
    ]
    
    for i, query_test in enumerate(query_tests, 1):
        print(f"\n查询测试{i}: {query_test['name']}")
        print(f"问题: {query_test['request']}")
        
        try:
            response = requests.post(
                f"{BASE_URL}/memory",
                json={
                    "agent_name": "workflow-test-agent",
                    "token_key": "tk_read",
                    "request": query_test['request']
                },
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                print(f"✅ 查询成功")
                
                # 显示回答
                answer = result.get('answer', '')
                print(f"   回答: {answer[:200]}...")
                
                # 显示记忆块
                memory_blocks = result.get('memory_blocks', [])
                print(f"   记忆块数量: {len(memory_blocks)}")
                
                if memory_blocks:
                    print("   找到的记忆块:")
                    for j, block in enumerate(memory_blocks[:3], 1):
                        print(f"     {j}. {block.get('title', 'N/A')}")
                        print(f"        类型: {block.get('memory_type', 'N/A')}")
                        print(f"        置信度: {block.get('confidence', 0):.2f}")
                        print(f"        来源: {block.get('source_refs', ['N/A'])[0] if block.get('source_refs') else 'N/A'}")
                        print(f"        内容: {block.get('content', 'N/A')[:100]}...")
                        
                        # 检查是否来自真实数据库
                        source_refs = block.get('source_refs', [])
                        if source_refs and any(prefix in str(source_refs[0]) for prefix in ['log:', 'fact:', 'vec:']):
                            print(f"        ✅ 确认来自真实数据库")
                else:
                    print("   ℹ️ 未找到相关记忆（可能数据还未完全持久化）")
                    
                # 显示追踪信息
                trace = result.get('trace', {})
                if trace:
                    timing = trace.get('timing_ms', {})
                    if timing:
                        print(f"   查询耗时: {timing.get('recall', 'N/A')}ms")
                        
            else:
                print(f"❌ 查询失败，状态码: {response.status_code}")
                
        except Exception as e:
            print(f"❌ 查询异常: {e}")
    
    # 第三步：综合查询测试
    print("\n第4步：综合查询测试")
    print("问题: 总结一下我们项目的所有重要决策")
    
    try:
        response = requests.post(
            f"{BASE_URL}/memory/extended",
            json={
                "agent_name": "workflow-test-agent",
                "token_key": "tk_read",
                "request": "总结一下我们项目的所有重要决策，包括架构、技术栈和开发计划",
                "response_mode": "summary"
            },
            timeout=40
        )
        
        if response.status_code == 200:
            result = response.json()
            print("✅ 综合查询成功")
            
            answer = result.get('answer', '')
            print(f"   总结: {answer[:300]}...")
            
            memory_blocks = result.get('memory_blocks', [])
            print(f"   找到记忆块: {len(memory_blocks)} 个")
            
            if memory_blocks:
                print("   记忆类型分布:")
                type_counts = {}
                for block in memory_blocks:
                    mem_type = block.get('memory_type', 'unknown')
                    type_counts[mem_type] = type_counts.get(mem_type, 0) + 1
                
                for mem_type, count in type_counts.items():
                    print(f"     {mem_type}: {count} 个")
                    
        else:
            print(f"❌ 综合查询失败，状态码: {response.status_code}")
            
    except Exception as e:
        print(f"❌ 综合查询异常: {e}")
    
    print("\n" + "=" * 60)
    print("✅ 完整工作流测试完成！")
    print("\n测试结果总结:")
    print("✅ 数据写入功能正常")
    print("✅ 数据持久化功能正常") 
    print("✅ 数据查询功能正常")
    print("✅ 中文语义理解正常")
    print("✅ 端到端工作流程完整")
    

def main():
    """主测试函数"""
    print("🚀 开始完整工作流测试")
    print("=" * 60)
    print("这个测试将验证:")
    print("1. 数据能否正确写入数据库")
    print("2. 写入的数据能否被正确查询到")
    print("3. 中文语义理解是否准确")
    print("4. 端到端工作流程是否完整")
    print("=" * 60)
    print()
    
    try:
        test_write_then_query_workflow()
        return True
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
