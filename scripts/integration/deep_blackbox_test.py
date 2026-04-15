"""
深度黑盒测试：多轮记忆查询与重组测试
测试记忆服务的核心功能：写入、查询、重排、格式化
"""

import json
import time
import httpx
from datetime import datetime

BASE_URL = "http://127.0.0.1:8000"
TIMEOUT = 180.0

TOKEN_READ = "tk_read"
TOKEN_RW = "tk_rw"

WS = "deep-blackbox-ws"
SESSION = "deep-test-session"
TASK = "deep-test-task"
AGENT = "deep-test-agent"

results = []


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def record(scenario, phase, req, resp):
    results.append({
        "scenario": scenario,
        "phase": phase,
        "timestamp": datetime.now().isoformat(),
        "request": req,
        "response_status": resp.status_code,
        "response_preview": (resp.text or "")[:500],
    })


def post(c, path, body):
    r = c.post(path, json=body, timeout=TIMEOUT)
    record(body.get("request_id", path), path, body, r)
    return r


def get(c, path):
    r = c.get(path, timeout=15.0)
    return r


def assert_ok(r, phase):
    if r.status_code not in (200,):
        log(f"[FAIL] {phase}: status={r.status_code}, body={r.text[:200]}")
        return False
    return True


def run_tests():
    with httpx.Client(base_url=BASE_URL, timeout=TIMEOUT, trust_env=False) as c:
        # ===== 第一轮：健康检查 =====
        log("=== 第1轮：健康检查 ===")
        r = get(c, "/health")
        log(f"Health: {r.status_code} -> {r.json()}")
        assert_ok(r, "health_check")

        # ===== 第二轮：写入事实性记忆 =====
        log("\n=== 第2轮：写入事实性记忆 ===")
        marker = f"MARKER-{int(time.time())}"
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_RW,
            "request": f"请记住：联系人「张三」的电话号码是138-0011-3800，邮箱是zhangsan@example.com。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-write-fact-{marker}",
            "dry_run": False,
            "write_back": True,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"写入事实: {r.status_code}")
        try:
            j = r.json()
            log(f"  answer: {j.get('answer', '')[:200]}")
            log(f"  writes: {j.get('writes', [])}")
            log(f"  trace.timing_ms: {j.get('trace', {}).get('timing_ms', {})}")
        except:
            log(f"  raw: {r.text[:300]}")

        time.sleep(1)

        # ===== 第三轮：写入语义知识 =====
        log("\n=== 第3轮：写入语义知识 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_RW,
            "request": "我最近在学习FastAPI框架，这是一个Python的现代Web框架，适合快速开发RESTful API。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-write-knowledge-{marker}",
            "dry_run": False,
            "write_back": True,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"写入知识: {r.status_code}")
        try:
            j = r.json()
            log(f"  answer: {j.get('answer', '')[:200]}")
            log(f"  writes: {j.get('writes', [])}")
        except:
            log(f"  raw: {r.text[:300]}")

        time.sleep(1)

        # ===== 第四轮：精确查询事实 =====
        log("\n=== 第4轮：精确查询事实 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_READ,
            "request": f"张三的电话号码是多少？请只根据记忆回答。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-query-fact-{marker}",
            "dry_run": False,
            "write_back": False,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"查询事实: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:300]}")
            blocks = j.get('memory_blocks', [])
            log(f"  memory_blocks: {len(blocks)}")
            for b in blocks[:3]:
                log(f"    - [{b.get('memory_type')}] {b.get('title')}: {b.get('content')[:100]}")
            trace = j.get('trace', {})
            log(f"  recall_breakdown: {trace.get('recall_breakdown', {})}")
            log(f"  timing_ms: {trace.get('timing_ms', {})}")
        except Exception as e:
            log(f"  ERROR: {e}, raw: {r.text[:300]}")

        time.sleep(1)

        # ===== 第五轮：语义查询 =====
        log("\n=== 第5轮：语义查询 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_READ,
            "request": "我最近在学习什么框架？请根据记忆回答。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-query-semantic-{marker}",
            "dry_run": False,
            "write_back": False,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"语义查询: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:300]}")
            blocks = j.get('memory_blocks', [])
            log(f"  memory_blocks: {len(blocks)}")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第六轮：混合查询（既读又写）====
        log("\n=== 第6轮：混合查询 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_RW,
            "request": f"记住新联系人「李四」的电话是139-0022-2800，同时查询张三的电话。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-mixed-{marker}",
            "dry_run": False,
            "write_back": True,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"混合查询: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:300]}")
            writes = j.get('writes', [])
            log(f"  writes: {writes}")
            blocks = j.get('memory_blocks', [])
            log(f"  memory_blocks: {len(blocks)}")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第七轮：dry_run 规划测试 =====
        log("\n=== 第7轮：Dry Run 规划 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_RW,
            "request": "若要把今天的会议记录写入记忆，请只做规划不要真写。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-dryrun-{marker}",
            "dry_run": True,
            "write_back": True,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"Dry run: {r.status_code}")
        try:
            j = r.json()
            writes = j.get('writes', [])
            log(f"  writes (should be empty or dry_run): {writes}")
            trace = j.get('trace', {})
            log(f"  write_actions: {trace.get('write_actions', [])}")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第八轮：中文+英文混合查询 =====
        log("\n=== 第8轮：中英混合查询 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_READ,
            "request": "What is Zhang San's phone number? And what framework am I learning recently?",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-bilingual-{marker}",
            "dry_run": False,
            "write_back": False,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"中英查询: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:400]}")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第9轮：测试 response_mode = summary =====
        log("\n=== 第9轮：Summary 模式 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_READ,
            "request": "总结我存储的所有记忆。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-summary-{marker}",
            "dry_run": False,
            "write_back": False,
            "response_mode": "summary",
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"Summary: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:400]}")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第10轮：中文润色测试 =====
        log("\n=== 第10轮：中文润色 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_READ,
            "request": "查询张三和李四的电话号码。",
            "workspace_id": WS,
            "session_id": SESSION,
            "task_id": TASK,
            "request_id": f"req-chinese-{marker}",
            "dry_run": False,
            "write_back": False,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"中文润色: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:400]}")
            trace = j.get('trace', {})
            log(f"  timing_ms: {trace.get('timing_ms', {})}")
            if 'localize_zh' in trace.get('timing_ms', {}):
                log(f"  [OK] Chinese localization was applied")
            else:
                log(f"  [INFO] Chinese localization not in timing (check config)")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第11轮：验证数据持久化（跨session查询）====
        log("\n=== 第11轮：跨Session持久化验证 ===")
        body = {
            "agent_name": AGENT,
            "token_key": TOKEN_READ,
            "request": "我之前记住的联系人有哪些？包括张三和李四。",
            "workspace_id": WS,
            "session_id": "different-session-999",
            "task_id": "different-task-999",
            "request_id": f"req-persist-{marker}",
            "dry_run": False,
            "write_back": False,
        }
        r = post(c, "/api/v1/memory/extended", body)
        log(f"跨Session查询: {r.status_code}")
        try:
            j = r.json()
            answer = j.get('answer', '')
            log(f"  answer: {answer[:400]}")
            blocks = j.get('memory_blocks', [])
            log(f"  memory_blocks count: {len(blocks)}")
            for b in blocks:
                log(f"    - [{b.get('memory_type')}] {b.get('title')}: {b.get('content')[:80]}")
        except Exception as e:
            log(f"  ERROR: {e}")

        time.sleep(1)

        # ===== 第12轮：错误token测试 =====
        log("\n=== 第12轮：非法Token测试 ===")
        body = {
            "agent_name": AGENT,
            "token_key": "invalid-token-xxx",
            "request": "测试非法token",
            "workspace_id": WS,
            "session_id": SESSION,
        }
        r = post(c, "/api/v1/memory", body)
        log(f"非法Token: {r.status_code} (expected 401/403)")
        if r.status_code in (401, 403):
            log(f"  [OK] Correctly rejected")
        else:
            log(f"  [WARN] Unexpected status")

        time.sleep(1)

        # ===== 第13轮：空请求测试 =====
        log("\n=== 第13轮：最小请求测试 ===")
        body = {
            "agent_name": "minimal-agent",
            "token_key": TOKEN_READ,
            "request": "hello",
        }
        r = post(c, "/api/v1/memory", body)
        log(f"最小请求: {r.status_code}")
        try:
            j = r.json()
            if r.status_code == 200:
                log(f"  [OK] answer: {j.get('answer', '')[:100]}")
            else:
                log(f"  [INFO] status={r.status_code}, detail={j.get('detail', '')}")
        except Exception as e:
            log(f"  ERROR: {e}")

        log("\n=== 所有测试轮次完成 ===")

    # 保存结果
    report = {
        "test_run_at": datetime.now().isoformat(),
        "base_url": BASE_URL,
        "total_rounds": len(results),
        "results": results,
    }
    with open("test_results/deep_blackbox_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    log(f"报告已保存到 test_results/deep_blackbox_report.json")


if __name__ == "__main__":
    import os
    os.makedirs("test_results", exist_ok=True)
    run_tests()
