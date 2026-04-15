"""
调试请求解释器
检查LLM是否正确识别了中文请求的意图
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app.services.request_interpreter import RequestInterpreter
from app.adapters.llm.openai_adapter import OpenAIAdapter
from app.domain.request_context import RequestContext


async def test_request_interpreter():
    """测试请求解释器对中文请求的理解"""
    print("=== 测试请求解释器 ===\n")
    
    # 创建LLM适配器
    llm = OpenAIAdapter({})
    interpreter = RequestInterpreter(llm)
    
    # 测试不同类型的中文请求
    test_requests = [
        "记录重要决策：项目决定采用微服务架构",
        "我们项目的最新决策是什么？", 
        "总结一下项目的架构选择",
        "技术栈决策：使用Python和React"
    ]
    
    for i, request in enumerate(test_requests, 1):
        print(f"测试{i}: {request}")
        
        try:
            # 模拟上下文
            context = {
                "agent_name": "test-agent",
                "workspace_id": "test-workspace",
                "has_read_permission": True,
                "has_write_permission": True
            }
            
            # 执行解释
            plan = await interpreter.interpret(request, context)
            
            print(f"✅ 解释成功")
            print(f"   请求类型: {plan.request_type.value}")
            print(f"   推理: {plan.reasoning}")
            print(f"   召回步骤数: {len(plan.recall_steps)}")
            print(f"   写入步骤数: {len(plan.write_steps)}")
            
            if plan.write_steps:
                print("   写入步骤:")
                for j, step in enumerate(plan.write_steps, 1):
                    print(f"     {j}. 目标层: {step.target_layer.value}")
                    print(f"        内容: {step.content[:50]}...")
                    print(f"        重要性: {step.importance_score}")
                    
        except Exception as e:
            print(f"❌ 解释失败: {e}")
            import traceback
            traceback.print_exc()
        
        print()


async def test_direct_write():
    """测试直接写入功能"""
    print("=== 测试直接写入功能 ===\n")
    
    from app.services.orchestrator import Orchestrator
    from app.domain.request_context import RequestContext
    from app.core.constants import TokenPermission
    
    orchestrator = Orchestrator()
    
    # 创建有完整权限的上下文
    ctx = RequestContext(
        tenant_id="default",
        workspace_id="test-workspace",
        agent_name="test-agent",
        token_permission=TokenPermission.READ_WRITE,
    )
    
    # 测试明确表示要写入的请求
    write_request = "记录：这是一个测试写入操作，微服务架构决策"
    
    print(f"写入请求: {write_request}")
    print("权限: READ_WRITE")
    print("dry_run: False")
    
    try:
        response = await orchestrator.process_request(ctx, write_request)
        
        print(f"✅ 处理成功")
        print(f"   请求ID: {response.request_id}")
        print(f"   回答: {response.answer[:200]}...")
        
        print(f"   写入结果数: {len(response.writes)}")
        if response.writes:
            for wr in response.writes:
                print(f"     - {wr.target}: {wr.status}")
                if wr.summary:
                    print(f"       {wr.summary}")
        else:
            print("   ⚠️ 没有写入结果")
            
    except Exception as e:
        print(f"❌ 处理失败: {e}")
        import traceback
        traceback.print_exc()


async def main():
    """主测试函数"""
    print("🧪 调试请求解释器\n")
    print("=" * 60)
    
    # 测试请求解释器
    await test_request_interpreter()
    
    print("=" * 60)
    
    # 测试直接写入
    await test_direct_write()
    
    print("\n" + "=" * 60)
    print("调试完成！")


if __name__ == "__main__":
    asyncio.run(main())
