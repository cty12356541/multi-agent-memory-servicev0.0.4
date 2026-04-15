"""对当前 configs/llm.json 的 LLM 做一次简单问答（Bearer：configs 中 QWEN_API_KEY，默认 token 可为 jinmings）。"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.adapters.llm.base import LLMMessage
from app.adapters.llm.openai_adapter import OpenAIAdapter
from app.core.config import load_config
from app.core.exceptions import BackendUnavailableError, LLMTimeoutError


async def run_qa(question: str, system: str, max_tokens: int) -> int:
    cfg = load_config(str(ROOT / "configs"))
    if not cfg.llm:
        print("错误: 未找到 LLM 配置（configs/llm.json）")
        return 1
    llm = cfg.llm
    conf = llm.__dict__
    adapter = OpenAIAdapter(conf)

    messages = [
        LLMMessage(role="system", content=system),
        LLMMessage(role="user", content=question),
    ]
    print(f"网关: {llm.base_url}  model={llm.model}  provider={llm.provider}")
    auth = (getattr(llm, "auth_type", None) or "").lower()
    if auth == "basic":
        has_secret = bool((llm.api_key or "").strip())
        print(f"Basic 用户: {getattr(llm, 'basic_auth_username', '') or '(未设)'}  密码已配置: {has_secret}")
        if not has_secret:
            print("提示: 在 configs/.env 设置 LLM_API_KEY=Basic 密码，或 PowerShell: $env:LLM_API_KEY='...'\n")
    elif auth in ("", "bearer"):
        raw = (llm.api_key or "").strip()
        print(f"Bearer token 长度: {len(raw)}（未设 QWEN_API_KEY 时默认常为 jinmings）")
        if not raw:
            print("提示: 在 configs/.env 设置 QWEN_API_KEY=... 或沿用 llm.json 默认值。\n")
    print(f"问题: {question}\n---")

    try:
        resp = await adapter.generate(messages, max_tokens=max_tokens)
    except BackendUnavailableError as e:
        print(f"调用失败: {e}")
        if "401" in str(e):
            print("通常为 Bearer token（QWEN_API_KEY / llm.json 默认值）与网关不一致。")
        return 2
    except LLMTimeoutError as e:
        print(f"超时: {e}")
        return 3
    print(f"模型回显: {resp.model}")
    print(f"finish_reason: {resp.finish_reason}")
    if resp.tokens_used:
        print(f"tokens: {resp.tokens_used}")
    print("---\n回答:\n")
    print(resp.content or "(空)")
    return 0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "-q",
        "--question",
        default="用两三句话解释什么是柏林噪声（Perlin noise）。",
        help="用户问题",
    )
    p.add_argument(
        "-s",
        "--system",
        default="/no_thinking",
        help="system 提示（Qwen 网关常用 /no_thinking）",
    )
    p.add_argument("--max-tokens", type=int, default=512)
    args = p.parse_args()
    code = asyncio.run(run_qa(args.question, args.system, args.max_tokens))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
