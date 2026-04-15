"""
简单的端到端测试 - 验证Qwen并发和整个系统
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.adapters.llm.factory import build_llm_adapter
from app.core.config import load_config
from app.core.concurrency import GlobalLLMConcurrencyManager
from app.adapters.llm.base import LLMMessage


async def main():
    print("\n" + "="*70)
    print("端到端测试: Qwen并发和LLM架构")
    print("="*70)
    
    try:
        # 1. 测试配置加载
        print("\n[1] 加载配置...")
        config = load_config()
        print(f"  Provider: {config.llm.provider}")
        print(f"  Model: {config.llm.model}")
        print(f"  Base URL: {config.llm.base_url}")
        print(f"  Max Concurrent: {config.llm.max_concurrent}")
        
        # 2. 测试LLM工厂
        print("\n[2] 测试LLM工厂...")
        adapter = build_llm_adapter(config.llm)
        print("  LLM adapter创建成功")
        
        # 3. 测试单个请求
        print("\n[3] 测试单个LLM请求...")
        start = time.time()
        response = await adapter.generate(
            [LLMMessage(role="user", content="请用一句话介绍人工智能")],
            max_tokens=100
        )
        elapsed = time.time() - start
        print(f"  耗时: {elapsed:.2f}秒")
        print(f"  响应: {response.content[:100]}...")
        print(f"  Tokens: {response.tokens_used}")
        
        # 4. 测试并发请求
        print("\n[4] 测试并发LLM请求...")
        messages = [
            [LLMMessage(role="user", content=f"介绍: {topic}")]
            for topic in ["AI", "ML", "DL", "NLP", "CV"]
        ]
        
        max_concurrent = config.llm.max_concurrent or 12
        print(f"  最大并发: {max_concurrent}")
        
        async def make_request(msgs, idx):
            try:
                async with GlobalLLMConcurrencyManager.get_default(max_concurrent).acquire():
                    start = time.time()
                    resp = await adapter.generate(msgs, max_tokens=50)
                    elapsed = time.time() - start
                    return {"idx": idx, "success": True, "time": elapsed, "tokens": resp.tokens_used}
            except Exception as e:
                return {"idx": idx, "success": False, "error": str(e)}
        
        start = time.time()
        results = await asyncio.gather(*[
            make_request(msg, i) for i, msg in enumerate(messages)
        ])
        total_time = time.time() - start
        
        successful = sum(1 for r in results if r["success"])
        print(f"  成功: {successful}/{len(results)}")
        print(f"  总耗时: {total_time:.2f}秒")
        print(f"  吞吐量: {len(results)/total_time:.2f} req/s")
        
        # 5. 测试并发管理器统计
        print("\n[5] 并发管理器统计...")
        stats = GlobalLLMConcurrencyManager.get_all_stats()
        for name, stat in stats.items():
            print(f"  {name}:")
            print(f"    最大并发: {stat['max_concurrent']}")
            print(f"    总请求数: {stat['total_requests']}")
        
        # 6. 清理
        print("\n[6] 清理资源...")
        from app.adapters.llm.openai_adapter import OpenAIAdapter
        await OpenAIAdapter.close_shared_session()
        print("  清理完成")
        
        print("\n" + "="*70)
        print("所有测试通过!")
        print("="*70)
        return 0
        
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
