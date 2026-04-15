import asyncio
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))

from app.stores.mid_term.postgres_log_store import PostgresMidTermLogStore
from app.core.config import get_config

async def debug_query():
    config = get_config()
    store = PostgresMidTermLogStore(config.postgres.__dict__)
    
    print("=== 步骤1: 查询数据库中的所有记录 ===")
    all_events = await store.query({}, limit=100)
    print(f"数据库中总共有 {len(all_events)} 条记录\n")
    
    if all_events:
        print("第一条记录的详细信息:")
        first = all_events[0]
        print(f"  - event_id: {first.metadata.get('event_id')}")
        print(f"  - event_type: {first.event_type.value}")
        print(f"  - content: {first.content[:50]}...")
        print(f"  - agent_name: {first.metadata.get('agent_name')}")
        print(f"  - workspace_id: {first.metadata.get('workspace_id')}")
        print(f"  - tenant_id: {first.metadata.get('tenant_id')}")
        print(f"  - importance_score: {first.importance_score}")
        print()
    
    print("=== 步骤2: 测试不同的过滤器 ===")
    
    # 测试1: 使用第一条记录的 agent_name 和 workspace_id
    if all_events:
        first_agent = all_events[0].metadata.get('agent_name')
        first_workspace = all_events[0].metadata.get('workspace_id')
        
        print(f"\n测试1: agent_name='{first_agent}', workspace_id='{first_workspace}'")
        result1 = await store.query({
            "agent_name": first_agent,
            "workspace_id": first_workspace
        }, limit=10)
        print(f"结果: {len(result1)} 条记录")
        
        # 测试2: 只用 agent_name
        print(f"\n测试2: 只用 agent_name='{first_agent}'")
        result2 = await store.query({
            "agent_name": first_agent
        }, limit=10)
        print(f"结果: {len(result2)} 条记录")
        
        # 测试3: 只用 workspace_id
        print(f"\n测试3: 只用 workspace_id='{first_workspace}'")
        result3 = await store.query({
            "workspace_id": first_workspace
        }, limit=10)
        print(f"结果: {len(result3)} 条记录")
        
        # 测试4: 使用错误的值
        print(f"\n测试4: agent_name='wrong_agent', workspace_id='wrong_workspace'")
        result4 = await store.query({
            "agent_name": "wrong_agent",
            "workspace_id": "wrong_workspace"
        }, limit=10)
        print(f"结果: {len(result4)} 条记录")
        
        # 测试5: 检查字段值是否有特殊字符或空格
        print(f"\n测试5: 检查字段值详细信息")
        for i, event in enumerate(all_events[:3]):
            agent = event.metadata.get('agent_name')
            workspace = event.metadata.get('workspace_id')
            print(f"记录{i+1}: agent_name='{agent}' (len={len(agent)}), workspace_id='{workspace}' (len={len(workspace)})")
            import repr
            print(f"  repr(agent_name)={repr(agent)}")
            print(f"  repr(workspace_id)={repr(workspace)}")

asyncio.run(debug_query())
