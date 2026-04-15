"""
测试匹配命名空间的写入和查询
确保写入和查询使用相同的工作空间和智能体
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.services.orchestrator import Orchestrator
from app.domain.request_context import RequestContext
from app.core.constants import TokenPermission


async def test_matched_namespace():
    """测试匹配的命名空间"""
    print("=== 测试匹配命名空间的写入和查询 ===\n")
    
    orchestrator = Orchestrator()
    
    # 使用一致的命名空间
    workspace_id = "matched-test-workspace"
    agent_name = "matched-test-agent"
    
    ctx = RequestContext.create(
        tenant_id="default",
        workspace_id=workspace_id,
        agent_name=agent_name,
        token_permission=TokenPermission.READ_WRITE,
    )
    
    print("使用一致的命名空间:")
    print(f"  工作空间: {workspace_id}")
    print(f"  智能体: {agent_name}")
    print()
    
    # 第1步：写入数据
    print("第1步：写入测试数据")
    write_requests = [
        "请写入：项目决定采用微服务架构",
        "存储：技术栈选择Python和React",
        "记录：数据库使用PostgreSQL"
    ]
    
    for i, request in enumerate(write_requests, 1):
        print(f"\n写入{i}: {request}")
        
        try:
            response = await orchestrator.process_request(ctx, request)
            print(f"✅ 写入成功")
            print(f"   请求ID: {response.request_id}")
            print(f"   LLM路由: {response.trace.llm_route}")
            
            if response.writes:
                for wr in response.writes:
                    print(f"   写入详情: {wr.target} - {wr.status}")
            
        except Exception as e:
            print(f"❌ 写入失败: {e}")
    
    # 等待数据持久化
    print("\n等待数据持久化...")
    await asyncio.sleep(2)
    
    # 第2步：直接查询数据库验证数据存在
    print("\n第2步：直接查询数据库验证数据")
    
    try:
        import asyncpg
        from app.core.config import get_config
        
        config = get_config()
        pg_config = config.postgres
        
        conn = await asyncpg.connect(
            host=pg_config.host,
            port=pg_config.port,
            database=pg_config.database,
            user=pg_config.user,
            password=pg_config.password
        )
        
        # 查询特定智能体和工作空间的数据
        events = await conn.fetch("""
            SELECT event_id, agent_name, workspace_id, source_text, created_at
            FROM mid_term_logs 
            WHERE agent_name = $1 AND workspace_id = $2
            ORDER BY created_at DESC
            LIMIT 5
        """, agent_name, workspace_id)
        
        await conn.close()
        
        if events:
            print(f"✅ 数据库中找到 {len(events)} 条记录")
            for i, event in enumerate(events, 1):
                print(f"  {i}. {event['source_text'][:50]}...")
                print(f"     智能体: {event['agent_name']}, 工作空间: {event['workspace_id']}")
        else:
            print("❌ 数据库中没有找到对应记录")
            return
            
    except Exception as e:
        print(f"❌ 数据库查询失败: {e}")
        return
    
    # 第3步：使用相同命名空间查询
    print("\n第3步：使用相同命名空间查询")
    
    query_requests = [
        "查询架构决策",
        "查找技术栈信息",
        "搜索数据库相关信息",
        "列出所有记录"
    ]
    
    for query in query_requests:
        print(f"\n查询: {query}")
        
        try:
            response = await orchestrator.process_request(ctx, query)
            
            print(f"✅ 查询成功")
            print(f"   找到记忆块: {len(response.memory_blocks)} 个")
            
            if response.memory_blocks:
                print("   记忆详情:")
                for block in response.memory_blocks[:3]:
                    print(f"   - {block.title}")
                    print(f"     类型: {block.memory_type.value}")
                    print(f"     内容: {block.content[:100]}...")
                    print(f"     来源: {block.source_refs[0] if block.source_refs else 'N/A'}")
            else:
                print("   ℹ️  未找到记忆（但数据库中确实有数据）")
                
        except Exception as e:
            print(f"❌ 查询失败: {e}")
    
    print("\n" + "=" * 60)
    print("✅ 测试完成")
    print("\n如果查询仍然返回0个记忆块，可能的原因:")
    print("1. 解释器fallback没有生成正确的召回步骤")
    print("2. 查询过滤器与数据库中的字段不匹配")
    print("3. 召回服务的查询逻辑有问题")


async def main():
    """主测试函数"""
    print("🔍 测试匹配命名空间的写入查询\n")
    print("=" * 60)
    
    await test_matched_namespace()


if __name__ == "__main__":
    asyncio.run(main())
