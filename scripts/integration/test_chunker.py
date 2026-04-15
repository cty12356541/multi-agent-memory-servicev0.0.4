"""测试LLM智能拆分功能"""
import asyncio
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO))

from app.adapters.llm.openai_adapter import OpenAIAdapter
from app.prompts.chunker_prompts import (
    CHUNKER_SYSTEM_PROMPT,
    build_chunker_user_message,
    get_chunker_output_schema,
)
from app.adapters.llm.base import LLMMessage

# 测试用例
test_cases = [
    {
        "name": "李总信息",
        "input": """请记住以下李总的个人信息：

姓名：李明辉
职位：技术总监
部门：研发中心
直属上级：张总
入职日期：2020年3月15日

联系方式：
- 手机号：138-5678-9012
- 办公电话：010-8888-6666
- 邮箱：liminghui@dwide.com
- 微信：li_minghui_cto

工作偏好：
- 会议时间：上午9:00-11:00 或 下午14:00-16:00
- 汇报方式：邮件优先，紧急情况可微信
- 决策风格：数据驱动，喜欢看到具体的指标和分析"""
    },
    {
        "name": "项目信息",
        "input": """记录项目信息：
项目名称：智能客服系统
负责人：王经理
开始日期：2024年1月
技术栈：Python、React、PostgreSQL
项目状态：进行中
预算：50万"""
    },
    {
        "name": "简单短文本（不应拆分）",
        "input": "请记住张三的电话是138-0011-2233"
    }
]

async def test_chunker():
    print("=" * 60)
    print("LLM智能拆分功能测试")
    print("=" * 60)
    
    # 初始化LLM适配器
    llm = OpenAIAdapter({
        "provider": "openai",
        "model": "Qwen3",
        "api_key": "jinmings",
        "base_url": "http://39.106.250.202:2521/v1",
        "timeout": 60.0,
        "temperature": 0.1,
    })
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"\n{'='*60}")
        print(f"测试 {i}: {test_case['name']}")
        print(f"{'='*60}")
        print(f"输入长度: {len(test_case['input'])} 字符")
        print(f"输入内容:\n{test_case['input'][:200]}...")
        
        # 检测是否为长文本写入请求
        is_write_intent = any(kw in test_case['input'] for kw in [
            "记住", "记录", "保存", "写入", "请记", "请记住",
            "remember", "save", "write down", "note that"
        ])
        is_long = len(test_case['input']) > 150
        
        print(f"\n检测结果: 长度={is_long}, 写入意图={is_write_intent}")
        
        if not (is_long and is_write_intent):
            print("→ 跳过拆分（不满足长文本写入条件）")
            continue
        
        print("→ 执行LLM智能拆分...")
        
        try:
            messages = [
                LLMMessage(role="system", content=CHUNKER_SYSTEM_PROMPT),
                LLMMessage(role="user", content=build_chunker_user_message(test_case['input'])),
            ]
            
            result = await llm.generate_structured(
                messages=messages,
                output_schema=get_chunker_output_schema(),
            )
            
            chunks = result.get("chunks", [])
            main_entity = result.get("main_entity", "")
            reasoning = result.get("reasoning", "")
            
            print(f"\n✓ 拆分成功!")
            print(f"  核心实体: {main_entity}")
            print(f"  拆分理由: {reasoning}")
            print(f"  拆分数量: {len(chunks)} 个片段")
            print(f"\n  拆分结果:")
            for j, chunk in enumerate(chunks, 1):
                print(f"    [{j}] {chunk}")
                
        except Exception as e:
            print(f"\n✗ 拆分失败: {e}")
    
    print(f"\n{'='*60}")
    print("测试完成")
    print(f"{'='*60}")

if __name__ == "__main__":
    asyncio.run(test_chunker())
