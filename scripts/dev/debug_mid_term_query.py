"""
专门调试中期记忆查询
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.stores.mid_term.postgres_log_store import PostgresMidTermLogStore
from app.services.recall_service import RecallService
from app.domain.request_context import RequestContext
from app.domain.plans import RecallStep
from app.core.constants import MemoryType, TokenPermission
from app.core.config import get_config


async def debug_mid_term():
    """调试中期记忆查询"""
    print("=== 中期记忆查询调试 ===\n")
    
    config = get_config()
    store = PostgresMidTermLogStore(config.postgres.__dict__)
    recall_service = RecallService()
    
    workspace_id = "e2e-test-workspace"
    agent_name = "e2e-test-agent"
    
    # 步骤1: 直接查询数据库
    print("步骤1: 直接查询数据库")
    events = await store.query({
        "agent_name": agent_name,
        "workspace_id": workspace_id
    })
    print(f"  数据库记录数: {len(events)}")
    
    if events:
        print("  前3条记录:")
        for i, event in enumerate(events[:3]):
            print(f"    {i+1}. {event.content[:60]}...")
            print(f"       event_type: {event.event_type.value}")
            print(f"       importance: {event.importance_score}")
    print()
    
    # 步骤2: 创建查询上下文
    print("步骤2: 创建查询上下文")
    ctx = RequestContext.create(
        tenant_id="default",
        workspace_id=workspace_id,
        agent_name=agent_name,
        token_permission=TokenPermission.READ_WRITE,
    )
    print(f"  ctx.workspace_id: {ctx.workspace_id}")
    print(f"  ctx.agent_name: {ctx.agent_name}")
    print()
    
    # 步骤3: 创建查询步骤
    print("步骤3: 创建查询步骤")
    recall_step = RecallStep(
        layers=[MemoryType.MID_TERM_LOG],
        filters={
            "agent_name": agent_name,
            "workspace_id": workspace_id
        },
        top_k=10
    )
    print(f"  查询图层: {[layer.value for layer in recall_step.layers]}")
    print(f"  查询过滤器: {recall_step.filters}")
    print(f"  top_k: {recall_step.top_k}")
    print()
    
    # 步骤4: 执行中期记忆查询
    print("步骤4: 执行中期记忆查询")
    memory_blocks = await recall_service._recall_mid_term(ctx, recall_step)
    print(f"  返回记忆块数: {len(memory_blocks)}")
    
    if memory_blocks:
        print("  记忆块详情:")
        for block in memory_blocks:
            print(f"    - {block.title}: {block.content[:50]}...")
            print(f"      confidence: {block.confidence}")
            print(f"      namespace: {block.namespace}")
    else:
        print("  ⚠️  中期记忆查询返回空结果")
    print()
    
    # 步骤5: 详细检查recall_service的查询过程
    print("步骤5: 手动执行查询过程（模拟recall_service逻辑）")
    
    # 检查recall_service内部的过滤器构建
    print("  recall_service内部使用的过滤器:")
    internal_filters = {
        "agent_name": ctx.agent_name,
        "workspace_id": ctx.workspace_id,
    }
    internal_filters.update(recall_step.filters)
    print(f"  {internal_filters}")
    
    # 执行实际查询
    direct_results = await store.query(internal_filters, limit=recall_step.top_k)
    print(f"  直接查询结果数: {len(direct_results)}")
    
    if direct_results:
        print("  直接查询结果:")
        for i, event in enumerate(direct_results[:2]):
            print(f"    {i+1}. {event.content[:50]}...")


asyncio.run(debug_mid_term())
