"""
直接测试Orchestrator
绕过HTTP层，直接测试业务逻辑
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.services.orchestrator import Orchestrator
from app.domain.request_context import RequestContext
from app.core.constants import TokenPermission


async def test_direct_write():
    """直接测试写入功能"""
    print("=== 直接测试Orchestrator写入功能 ===\n")
    
    orchestrator = Orchestrator()
    
    # 创建有写入权限的上下文
    ctx = RequestContext.create(
        tenant_id="default",
        workspace_id="test-workspace",
        agent_name="test-agent",
        token_permission=TokenPermission.READ_WRITE,
    )
    
    # 测试不同的写入请求
    test_requests = [
        "请写入：测试写入功能，微服务架构决策",
        "存储：技术栈选择Python和React",
        "记录：重要决策，使用Docker容器化",
    ]
    
    for i, request in enumerate(test_requests, 1):
        print(f"测试{i}: {request}")
        
        try:
            response = await orchestrator.process_request(ctx, request)
            
            print(f"✅ 处理成功")
            print(f"   请求ID: {response.request_id}")
            print(f"   回答: {response.answer[:200]}...")
            print(f"   记忆块数: {len(response.memory_blocks)}")
            print(f"   写入结果数: {len(response.writes)}")
            
            if response.writes:
                print("   写入详情:")
                for wr in response.writes:
                    print(f"     - 目标: {wr.target}")
                    print(f"       状态: {wr.status}")
                    print(f"       摘要: {wr.summary}")
            else:
                print("   ⚠️ 写入结果数组为空")
                
            # 显示trace信息
            if response.trace:
                print(f"   LLM路由: {response.trace.llm_route}")
                write_actions = response.trace.write_actions or []
                if write_actions:
                    print(f"   Trace写入操作: {len(write_actions)} 个")
                    for action in write_actions:
                        print(f"     - {action}")
                else:
                    print("   ⚠️ Trace中没有写入操作")
                    
        except Exception as e:
            print(f"❌ 处理失败: {e}")
            import traceback
            traceback.print_exc()
        
        print()


async def test_write_then_query():
    """测试写入后查询"""
    print("=== 测试写入后查询 ===\n")
    
    orchestrator = Orchestrator()
    
    ctx = RequestContext.create(
        tenant_id="default",
        workspace_id="test-workspace-2",
        agent_name="test-agent",
        token_permission=TokenPermission.READ_WRITE,
    )
    
    # 第一步：写入
    print("第1步：写入数据")
    write_request = "请写入：项目决定采用微服务架构，使用FastAPI和React"
    
    try:
        write_response = await orchestrator.process_request(ctx, write_request)
        print(f"✅ 写入请求成功")
        print(f"   请求ID: {write_response.request_id}")
        print(f"   写入结果数: {len(write_response.writes)}")
        
    except Exception as e:
        print(f"❌ 写入失败: {e}")
        return
    
    print()
    
    # 第二步：查询
    print("第2步：查询刚才写入的数据")
    query_request = "我们项目的架构决策是什么？"
    
    try:
        query_response = await orchestrator.process_request(ctx, query_request)
        print(f"✅ 查询请求成功")
        print(f"   请求ID: {query_response.request_id}")
        print(f"   记忆块数: {len(query_response.memory_blocks)}")
        
        if query_response.memory_blocks:
            print("   找到的记忆:")
            for block in query_response.memory_blocks[:3]:
                print(f"     - {block.title}")
                print(f"       类型: {block.memory_type}")
                print(f"       内容: {block.content[:100]}...")
        else:
            print("   ℹ️ 未找到相关记忆")
            
    except Exception as e:
        print(f"❌ 查询失败: {e}")


async def main():
    """主测试函数"""
    print("🧪 直接测试Orchestrator\n")
    print("=" * 60)
    
    # 测试直接写入
    await test_direct_write()
    
    print("=" * 60)
    
    # 测试写入后查询
    await test_write_then_query()
    
    print("\n" + "=" * 60)
    print("测试完成！")


if __name__ == "__main__":
    asyncio.run(main())
