"""
调试查询过程，添加详细的日志输出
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


# 修改 request_interpreter 添加调试输出
import app.services.request_interpreter as interpreter_module
original_interpret = interpreter_module.RequestInterpreter.interpret

async def debug_interpret(self, ctx, user_input):
    result = await original_interpret(self, ctx, user_input)
    print(f"🔍 [请求解释器]")
    print(f"   输入: {user_input}")
    print(f"   写入步骤数: {len(result.write_steps)}")
    print(f"   查询步骤数: {len(result.recall_steps)}")
    
    if result.recall_steps:
        for i, step in enumerate(result.recall_steps):
            print(f"   查询步骤{i+1}:")
            print(f"     - 图层: {[layer.value for layer in step.layers]}")
            print(f"     - 过滤器: {step.filters}")
            print(f"     - top_k: {step.top_k}")
    
    return result

interpreter_module.RequestInterpreter.interpret = debug_interpret


# 修改 recall_service 添加调试输出
import app.services.recall_service as recall_module
original_recall = recall_module.RecallService.recall

async def debug_recall(self, ctx, recall_steps):
    print(f"🔍 [记忆召回服务]")
    print(f"   总查询步骤数: {len(recall_steps)}")
    
    results = await original_recall(self, ctx, recall_steps)
    print(f"   总返回记忆块数: {len(results)}")
    
    return results

recall_module.RecallService.recall = debug_recall

original_recall_mid_term = recall_module.RecallService._recall_mid_term

async def debug_recall_mid_term(self, ctx, step):
    print(f"🔍 [中期记忆查询]")
    print(f"   ctx.workspace_id: {ctx.workspace_id}")
    print(f"   ctx.agent_name: {ctx.agent_name}")
    print(f"   step.filters: {step.filters}")
    print(f"   step.top_k: {step.top_k}")
    
    result = await original_recall_mid_term(self, ctx, step)
    print(f"   返回结果数: {len(result)}")
    
    return result

recall_module.RecallService._recall_mid_term = debug_recall_mid_term


async def test_query_debug():
    """调试查询过程"""
    print("=== 查询过程调试 ===\n")
    
    config = get_config()
    store = PostgresMidTermLogStore(config.postgres.__dict__)
    
    # 使用相同的命名空间
    workspace_id = "e2e-test-workspace"
    agent_name = "e2e-test-agent"
    
    # 首先确认数据库中有数据
    print("步骤1: 确认数据库中有数据")
    events = await store.query({
        "agent_name": agent_name,
        "workspace_id": workspace_id
    })
    print(f"  数据库记录数: {len(events)}")
    if events:
        for i, event in enumerate(events[:2]):
            print(f"  记录{i+1}: {event.content[:50]}...")
    print()
    
    # 现在测试查询
    print("步骤2: 执行查询")
    orchestrator = Orchestrator()
    ctx = RequestContext.create(
        tenant_id="default",
        workspace_id=workspace_id,
        agent_name=agent_name,
        token_permission=TokenPermission.READ_WRITE,
    )
    
    query_request = "查询之前记录的数据库决策"
    print(f"  查询请求: {query_request}\n")
    
    response = await orchestrator.process_request(ctx, query_request)
    
    print(f"\n步骤3: 查询结果")
    print(f"  返回记忆块数: {len(response.memory_blocks)}")
    print(f"  写入操作数: {len(response.writes)}")
    print(f"  回答: {response.answer[:100]}...")


asyncio.run(test_query_debug())
