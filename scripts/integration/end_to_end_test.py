"""
端到端测试：完整的写入和查询流程
模拟 Orchestrator 的实际行为
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.services.orchestrator import Orchestrator
from app.domain.request_context import RequestContext
from app.core.constants import TokenPermission
from app.stores.mid_term.postgres_log_store import PostgresMidTermLogStore
from app.core.config import get_config


async def test_end_to_end():
    """完整的端到端测试"""
    print("=== 端到端测试：写入和查询 ===\n")
    
    config = get_config()
    store = PostgresMidTermLogStore(config.postgres.__dict__)
    
    # 使用固定的命名空间
    workspace_id = "e2e-test-workspace"
    agent_name = "e2e-test-agent"
    
    print(f"使用命名空间:")
    print(f"  workspace_id: {workspace_id}")
    print(f"  agent_name: {agent_name}")
    print()
    
    # 清理旧数据（如果存在）
    print("步骤0: 清理旧数据")
    old_events = await store.query({
        "agent_name": agent_name,
        "workspace_id": workspace_id
    })
    print(f"  找到 {len(old_events)} 条旧记录")
    print()
    
    # 步骤1: 通过 Orchestrator 写入数据
    print("步骤1: 通过 Orchestrator 写入数据")
    orchestrator = Orchestrator()
    ctx = RequestContext.create(
        tenant_id="default",
        workspace_id=workspace_id,
        agent_name=agent_name,
        token_permission=TokenPermission.READ_WRITE,
    )
    
    write_request = "请写入：端到端测试数据，重要决策是使用PostgreSQL数据库"
    print(f"  写入请求: {write_request}")
    
    write_response = await orchestrator.process_request(ctx, write_request)
    print(f"  写入响应: {write_response.answer[:100]}...")
    print(f"  写入操作数量: {len(write_response.writes)}")
    print()
    
    # 步骤2: 直接查询数据库，验证数据是否写入
    print("步骤2: 直接查询数据库验证写入")
    events = await store.query({
        "agent_name": agent_name,
        "workspace_id": workspace_id
    })
    print(f"  数据库中有 {len(events)} 条记录")
    
    if events:
        print(f"  最新记录内容: {events[0].content[:80]}...")
    print()
    
    # 步骤3: 通过 Orchestrator 查询数据
    print("步骤3: 通过 Orchestrator 查询数据")
    query_request = "查询之前记录的数据库决策"
    print(f"  查询请求: {query_request}")
    
    query_response = await orchestrator.process_request(ctx, query_request)
    print(f"  查询响应: {query_response.answer[:100]}...")
    print(f"  返回的记忆块数量: {len(query_response.memory_blocks)}")
    
    if query_response.memory_blocks:
        print("\n  记忆块详情:")
        for block in query_response.memory_blocks:
            print(f"    - {block.title}: {block.content[:50]}...")
    else:
        print("  ⚠️  没有找到任何记忆块！")
    print()
    
    # 步骤4: 对比数据库查询结果和Orchestrator查询结果
    print("步骤4: 结果对比分析")
    print(f"  数据库直接查询: {len(events)} 条记录")
    print(f"  Orchestrator查询: {len(query_response.memory_blocks)} 条记忆块")
    
    if len(events) > 0 and len(query_response.memory_blocks) == 0:
        print("\n  🔍 问题诊断:")
        print("     数据库有数据，但Orchestrator查询返回空结果")
        print("     可能的原因:")
        print("     1. 查询过滤器不匹配")
        print("     2. RequestContext中的字段值不一致")
        print("     3. recall_service的查询逻辑有问题")
        
        # 检查实际的查询参数
        print("\n  🔍 检查查询参数:")
        print(f"     ctx.workspace_id = {ctx.workspace_id}")
        print(f"     ctx.agent_name = {ctx.agent_name}")
        print(f"     ctx.tenant_id = {ctx.tenant_id}")
        print(f"     ctx.session_id = {ctx.session_id}")
    elif len(events) > 0 and len(query_response.memory_blocks) > 0:
        print("\n  ✅ 测试成功！查询正常工作")


asyncio.run(test_end_to_end())
