"""
Direct E2E Test - 手动触发 lifespan
"""

import sys
import os
os.chdir(r"D:\公司项目\multi-agent-memory-servicev0.0.3")
sys.path.insert(0, os.path.join(os.getcwd(), "src"))

import asyncio
import time

async def test():
    # 手动初始化
    from memory_service.main import app, create_app
    from memory_service.core.config import Config
    
    print("=" * 60)
    print("Memory Service Direct E2E Test")
    print("=" * 60)
    
    # 触发 lifespan 初始化
    async with app.router.lifespan_context(app):
        from memory_service.main import get_orchestrator
        
        try:
            orch = get_orchestrator()
            print("[OK] Orchestrator ready")
        except Exception as e:
            print(f"[ERR] Orchestrator not ready: {e}")
            return
        
        # 测试用例
        test_cases = [
            {"name": "基础中文", "write": "我最喜欢苹果", "recall": "我最喜欢什么?", "expect": "苹果"},
            {"name": "数字", "write": "手机号13812345678", "recall": "手机号是多少?", "expect": "138"},
        ]
        
        namespace = "test/e2e"
        agent_id = "test"
        
        for i, tc in enumerate(test_cases, 1):
            name = tc["name"]
            write = tc["write"]
            recall = tc["recall"]
            expect = tc["expect"]
            
            print(f"\n[{i}/{len(test_cases)}] {name}")
            
            # 写入
            start = time.time()
            try:
                wr = await orch.process_request(
                    query=f"记住: {write}",
                    namespace=namespace,
                    agent_id=agent_id,
                )
                write_ms = (time.time() - start) * 1000
                print(f"  Write: {wr.get('success')} ({write_ms:.0f}ms)")
            except Exception as e:
                print(f"  Write: FAIL - {e}")
                continue
            
            await asyncio.sleep(0.2)
            
            # 召回
            start = time.time()
            try:
                rr = await orch.process_request(
                    query=recall,
                    namespace=namespace,
                    agent_id=agent_id,
                )
                recall_ms = (time.time() - start) * 1000
                content = rr.get("content", "")
                route = rr.get("route", "unknown")
                found = expect in content
                
                print(f"  Recall: OK ({recall_ms:.0f}ms)")
                print(f"    Route: {route}")
                print(f"    Content: {content[:80]}...")
                print(f"    Expected '{expect}': {found}")
            except Exception as e:
                print(f"  Recall: FAIL - {e}")
        
        print("\n" + "=" * 60)

if __name__ == "__main__":
    asyncio.run(test())