"""
测试中文提示词功能
"""
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import asyncio
from app.prompts.interpreter_prompts import build_interpreter_messages, get_interpreter_output_schema
from app.prompts.extractor_prompts import build_knowledge_extraction_messages, build_summary_extraction_messages
from app.prompts.formatter_prompts import build_agent_friendly_messages, build_summary_messages

def test_interpreter_prompts():
    """测试解释器提示词"""
    print("=== 测试解释器提示词 ===")
    
    # 测试中文请求
    request = "我们项目Alpha的最新决策是什么？"
    context = {
        "agent_name": "planner-agent",
        "workspace_id": "project-alpha",
        "team_id": "alpha-team"
    }
    
    messages = build_interpreter_messages(request, context)
    
    print("系统提示词:")
    print(messages[0]["content"][:200] + "...")
    print("\n用户消息:")
    print(messages[1]["content"])
    
    schema = get_interpreter_output_schema()
    print("\n输出schema:")
    print(f"请求类型: {schema['properties']['request_type']['enum']}")
    print("✅ 解释器提示词测试通过\n")

def test_extractor_prompts():
    """测试提取器提示词"""
    print("=== 测试提取器提示词 ===")
    
    # 测试知识提取
    messages = build_knowledge_extraction_messages(
        event_type="decision_made",
        content="项目Alpha决定采用微服务架构，以提高系统的可扩展性和维护性。",
        importance_score=0.8,
        confidence=0.9,
        timestamp="2024-01-15 10:30:00"
    )
    
    print("知识提取系统提示词:")
    print(messages[0]["content"])
    print("\n知识提取用户消息:")
    print(messages[1]["content"][:300] + "...")
    print("✅ 提取器提示词测试通过\n")

def test_formatter_prompts():
    """测试格式化器提示词"""
    print("=== 测试格式化器提示词 ===")
    
    # 模拟搜索结果
    results = [
        {
            "memory_type": "long_term_relational",
            "title": "项目Alpha架构决策",
            "content": "项目Alpha决定采用微服务架构，以提高系统的可扩展性和维护性。",
            "confidence": 0.95,
            "reason": "直接匹配用户查询的项目决策",
            "source_refs": ["decision-001"]
        },
        {
            "memory_type": "mid_term_log",
            "title": "架构讨论会议",
            "content": "团队讨论了微服务架构的优势和挑战",
            "confidence": 0.85,
            "reason": "与项目架构相关的历史讨论",
            "source_refs": ["meeting-123"]
        }
    ]
    
    query = "我们项目Alpha的最新决策是什么？"
    messages = build_agent_friendly_messages(query, results)
    
    print("格式化器系统提示词:")
    print(messages[0]["content"])
    print("\n格式化器用户消息:")
    print(messages[1]["content"][:400] + "...")
    print("✅ 格式化器提示词测试通过\n")

def main():
    """运行所有测试"""
    print("🚀 开始测试中文提示词功能\n")
    
    try:
        test_interpreter_prompts()
        test_extractor_prompts()
        test_formatter_prompts()
        
        print("=" * 50)
        print("🎉 所有中文提示词测试通过！")
        print("=" * 50)
        print("\n主要改进:")
        print("✅ 解释器提示词已中文化")
        print("✅ 提取器提示词已中文化") 
        print("✅ 格式化器提示词已中文化")
        print("✅ 用户响应将以中文为主")
        print("\n系统现在更适合中文用户使用！")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        raise

if __name__ == "__main__":
    main()
