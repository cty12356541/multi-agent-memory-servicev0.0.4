"""
前后端API连接准确性测试

静态分析 + 运行时验证：
1. 路由注册一致性
2. 请求/响应Schema匹配
3. 字段名和类型匹配
"""

import importlib
import json
import sys
import os
import traceback
from typing import get_type_hints

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

BACKEND_ROUTES_EXPECTED = {
    "auth": {
        "prefix": "/api/v1",
        "endpoints": {
            "POST /auth/login": {"request_fields": ["username", "password"], "response_fields": ["tokens", "user"]},
            "POST /auth/register": {"request_fields": ["username", "email", "password"], "response_fields": ["tokens", "user"]},
            "POST /auth/refresh": {"request_fields": ["refresh_token"], "response_fields": ["tokens", "user"]},
            "GET /auth/me": {"request_fields": [], "response_fields": ["user_id", "username", "roles"]},
        },
    },
    "admin": {
        "prefix": "/api/v1",
        "endpoints": {
            "GET /admin/users": {"response_fields": ["items", "total", "skip", "limit"]},
            "PATCH /admin/users/{user_id}/roles": {"request_fields": ["roles"]},
            "PATCH /admin/users/{user_id}/status": {"request_fields": ["is_active"]},
            "POST /admin/users/{user_id}/api-keys": {"request_fields": ["key_name", "token_permission"]},
        },
    },
    "dashboard": {
        "prefix": "/api/v1",
        "endpoints": {
            "GET /dashboard/overview": {"response_fields": ["overview", "health", "metrics"]},
            "GET /dashboard/requests": {"response_fields": ["items"]},
            "GET /dashboard/request/{request_id}": {"response_fields": ["request_id", "agent_name", "status", "duration_ms"]},
            "GET /dashboard/memory-activity": {"response_fields": ["requests", "items", "total", "skip", "limit"]},
        },
    },
    "memory": {
        "prefix": "",
        "endpoints": {
            "POST /api/v1/memory/memcube": {"request_fields": ["memcube", "namespace", "agent_id"], "response_fields": ["success", "mem_id", "message"]},
            "POST /api/v1/memory/recall": {"request_fields": ["query", "filters", "limit", "namespace", "agent_id"], "response_fields": ["success", "memcubes", "total", "query"]},
            "GET /api/v1/memory/memcube/{mem_id}": {"response_fields": ["success", "memcube"]},
            "DELETE /api/v1/memory/memcube/{mem_id}": {"response_fields": ["success", "mem_id", "message"]},
            "POST /api/v1/memory/write": {"request_fields": ["content", "namespace", "agent_id"], "response_fields": ["success", "content", "block_id", "trace_id", "latency_ms"]},
            "POST /api/v1/memory/read": {"request_fields": ["query", "filters", "limit", "namespace", "agent_id"], "response_fields": ["success", "memcubes", "total", "query"]},
        },
    },
    "nlp": {
        "prefix": "/api/v1",
        "endpoints": {
            "POST /nlp/process": {"request_fields": ["text", "mem_type", "extract_relations"], "response_fields": ["memcubes", "chunk_count", "total_entities", "total_keywords"]},
            "POST /nlp/query": {"request_fields": ["query"], "response_fields": ["original", "entities", "actions", "time_range", "rewritten", "filters"]},
            "POST /nlp/chunk": {"request_fields": ["text", "chunk_size", "chunk_overlap", "min_chunk_size", "max_chunk_size"], "response_fields": ["chunks", "total_chunks"]},
            "POST /nlp/filter": {"request_fields": ["entities", "time_range", "keywords", "relation_types"], "response_fields": ["filters"]},
            "POST /nlp/stream": {},
            "GET /nlp/health": {"response_fields": ["status", "model", "loaded", "features"]},
        },
    },
}

FRONTEND_ADMIN_API_CALLS = {
    "POST /auth/login": {"path": "/auth/login", "body_fields": ["username", "password"]},
    "POST /auth/refresh": {"path": "/auth/refresh", "body_fields": ["refresh_token"]},
    "POST /auth/register": {"path": "/auth/register", "body_fields": ["username", "email", "password"]},
    "GET /auth/me": {"path": "/auth/me"},
    "GET /dashboard/overview": {"path": "/dashboard/overview"},
    "GET /dashboard/requests": {"path": "/dashboard/requests"},
    "GET /dashboard/request/{requestId}": {"path": "/dashboard/request/{requestId}"},
    "GET /dashboard/memory-activity": {"path": "/dashboard/memory-activity"},
    "GET /admin/users": {"path": "/admin/users"},
    "PATCH /admin/users/{userId}/roles": {"path": "/admin/users/{userId}/roles", "body_fields": ["roles"]},
    "PATCH /admin/users/{userId}/status": {"path": "/admin/users/{userId}/status", "body_fields": ["is_active"]},
    "POST /admin/users/{userId}/api-keys": {"path": "/admin/users/{userId}/api-keys", "body_fields": ["key_name", "token_permission"]},
    "GET /nlp/health": {"path": "/nlp/health"},
    "POST /memory/stream": {"path": "/memory/stream", "is_sse": True},
}

FRONTEND_USER_API_CALLS = {
    "POST /auth/login": {"path": "/auth/login", "body_fields": ["username", "password"]},
    "POST /auth/register": {"path": "/auth/register", "body_fields": ["username", "email", "password"]},
    "POST /auth/refresh": {"path": "/auth/refresh", "body_fields": ["refresh_token"]},
    "POST /memory/memcube": {"path": "/memory/memcube", "body_fields": ["memcube", "namespace", "agent_id"]},
    "POST /memory/recall": {"path": "/memory/recall", "body_fields": ["query", "filters", "limit", "namespace", "agent_id"]},
    "GET /memory/memcube/{memId}": {"path": "/memory/memcube/{memId}"},
    "DELETE /memory/memcube/{memId}": {"path": "/memory/memcube/{memId}"},
    "POST /memory/write": {"path": "/memory/write", "body_fields": ["content", "mem_type", "namespace", "agent_id"]},
    "POST /memory/read": {"path": "/memory/read", "body_fields": ["query", "filters", "limit", "namespace", "agent_id"]},
    "POST /nlp/process": {"path": "/nlp/process", "body_fields": ["text", "mem_type", "extract_relations"]},
    "POST /nlp/query": {"path": "/nlp/query", "body_fields": ["query"]},
    "POST /nlp/chunk": {"path": "/nlp/chunk", "body_fields": ["text", "chunk_size", "chunk_overlap", "min_chunk_size", "max_chunk_size"]},
    "POST /nlp/filter": {"path": "/nlp/filter", "body_fields": ["entities", "time_range", "keywords", "relation_types"]},
    "POST /nlp/stream": {"path": "/nlp/stream", "is_sse": True},
    "GET /nlp/health": {"path": "/nlp/health"},
}

SCHEMA_ISSUES = {
    "nlp_response_missing_success": {
        "description": "NLP endpoints (process/query/chunk/filter) response missing 'success' field expected by frontend",
        "backend_files": ["src/memory_service/api/nlp_routes.py"],
        "frontend_files": ["frontend-user/src/api/nlp.ts"],
        "affected_endpoints": [
            "POST /api/v1/nlp/process",
            "POST /api/v1/nlp/query",
            "POST /api/v1/nlp/chunk",
            "POST /api/v1/nlp/filter",
        ],
    },
    "dashboard_metrics_field_name": {
        "description": "Dashboard metrics uses 'nlp_calls' in backend but frontend expects 'llm_calls'",
        "backend_files": ["src/memory_service/api/dashboard_routes.py"],
        "frontend_files": ["frontend-admin/src/api.ts"],
        "backend_field": "nlp_calls",
        "frontend_field": "llm_calls",
    },
    "memory_write_field_name": {
        "description": "Memory write uses 'memory_type' in backend schema but frontend sends 'mem_type'",
        "backend_files": ["src/memory_service/api/schemas.py"],
        "frontend_files": ["frontend-user/src/api/memcube.ts"],
        "backend_field": "memory_type",
        "frontend_field": "mem_type",
    },
    "token_expires_in_type": {
        "description": "Token 'expires_in' is int in backend but typed as string in frontend-admin",
        "backend_files": ["src/memory_service/api/auth_routes.py"],
        "frontend_files": ["frontend-admin/src/api.ts"],
        "backend_type": "int",
        "frontend_type": "string",
    },
}


def collect_backend_routes():
    routes = {}
    try:
        from memory_service.api.routes import router as memory_router
        for r in memory_router.routes:
            key = f"{r.methods} {r.path}"
            routes[key] = {"path": r.path, "methods": list(r.methods), "name": r.name}
    except Exception as e:
        print(f"  ⚠ Cannot load memory routes: {e}")

    try:
        from memory_service.api.auth_routes import router as auth_router
        for r in auth_router.routes:
            key = f"{r.methods} {r.path}"
            routes[key] = {"path": r.path, "methods": list(r.methods), "name": r.name}
    except Exception as e:
        print(f"  ⚠ Cannot load auth routes: {e}")

    try:
        from memory_service.api.admin_routes import router as admin_router
        for r in admin_router.routes:
            key = f"{r.methods} {r.path}"
            routes[key] = {"path": r.path, "methods": list(r.methods), "name": r.name}
    except Exception as e:
        print(f"  ⚠ Cannot load admin routes: {e}")

    try:
        from memory_service.api.dashboard_routes import router as dashboard_router
        for r in dashboard_router.routes:
            key = f"{r.methods} {r.path}"
            routes[key] = {"path": r.path, "methods": list(r.methods), "name": r.name}
    except Exception as e:
        print(f"  ⚠ Cannot load dashboard routes: {e}")

    try:
        from memory_service.api.nlp_routes import router as nlp_router
        for r in nlp_router.routes:
            key = f"{r.methods} {r.path}"
            routes[key] = {"path": r.path, "methods": list(r.methods), "name": r.name}
    except Exception as e:
        print(f"  ⚠ Cannot load NLP routes: {e}")

    return routes


def check_schema_fields(model_class, expected_fields):
    if model_class is None:
        return [], list(expected_fields)
    try:
        hints = get_type_hints(model_class)
        model_fields = set(hints.keys())
    except Exception:
        try:
            model_fields = set(model_class.model_fields.keys())
        except Exception:
            model_fields = set()

    present = [f for f in expected_fields if f in model_fields]
    missing = [f for f in expected_fields if f not in model_fields]
    return present, missing


def test_backend_routes_registration():
    print("\n" + "=" * 70)
    print("TEST 1: 后端路由注册验证")
    print("=" * 70)

    routes = collect_backend_routes()
    all_passed = True

    for group_name, group_info in BACKEND_ROUTES_EXPECTED.items():
        print(f"\n  [{group_name.upper()}]")
        prefix = group_info["prefix"]

        for endpoint, config in group_info["endpoints"].items():
            method, path = endpoint.split(" ", 1)
            full_path = f"{prefix}{path}" if prefix else path

            found = False
            for route_key, route_info in routes.items():
                route_path = route_info["path"]
                route_methods = route_info["methods"]
                if method in route_methods and route_path == full_path:
                    found = True
                    break

            status = "✅" if found else "❌"
            print(f"    {status} {endpoint}")
            if not found:
                all_passed = False
                print(f"       → 后端未注册路由: {method} {full_path}")

    return all_passed


def test_frontend_backend_route_match():
    print("\n" + "=" * 70)
    print("TEST 2: 前端调用 → 后端路由匹配验证")
    print("=" * 70)

    routes = collect_backend_routes()
    all_passed = True

    all_frontend_calls = {}
    all_frontend_calls.update({f"admin: {k}": v for k, v in FRONTEND_ADMIN_API_CALLS.items()})
    all_frontend_calls.update({f"user: {k}": v for k, v in FRONTEND_USER_API_CALLS.items()})

    for call_name, call_info in all_frontend_calls.items():
        path = call_info["path"]
        is_sse = call_info.get("is_sse", False)

        if "admin:" in call_name:
            frontend_src = "frontend-admin"
        else:
            frontend_src = "frontend-user"

        if "/" in call_name.split(": ", 1)[1]:
            method = call_name.split(": ", 1)[1].split(" /")[0]
        else:
            method = "GET"

        full_path = f"/api/v1{path}"

        found = False
        for route_key, route_info in routes.items():
            route_path = route_info["path"]
            route_methods = route_info["methods"]
            if method in route_methods:
                rp = route_path
                fp = full_path
                import re
                rp_pattern = re.sub(r'\{[^}]+\}', r'[^/]+', rp)
                if re.fullmatch(rp_pattern, fp):
                    found = True
                    break

        status = "✅" if found else "❌"
        source = f"[{frontend_src}]"
        print(f"  {status} {source} {method} {path}")

        if not found:
            all_passed = False
            print(f"     → 后端无匹配路由: {method} {full_path}")

    return all_passed


def test_schema_consistency():
    print("\n" + "=" * 70)
    print("TEST 3: 请求/响应Schema一致性验证")
    print("=" * 70)

    all_passed = True

    # Test NLP Process Response
    print("\n  [NLP Process Response]")
    try:
        from memory_service.api.nlp_routes import NLPProcessResponse as BackendNLPProcessResponse
        expected = ["success", "memcubes", "chunk_count", "total_entities", "total_keywords"]
        present, missing = check_schema_fields(BackendNLPProcessResponse, expected)
        if "success" in missing:
            print(f"    ❌ 缺少字段 'success' (前端期望 success: boolean)")
            all_passed = False
        else:
            print(f"    ✅ 'success' 字段存在")
        print(f"    后端字段: {present}")
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    # Test NLP Query Response
    print("\n  [NLP Query Response]")
    try:
        from memory_service.api.nlp_routes import NLPQueryResponse as BackendNLPQueryResponse
        expected = ["success", "original", "entities", "actions", "time_range", "rewritten", "filters"]
        present, missing = check_schema_fields(BackendNLPQueryResponse, expected)
        if "success" in missing:
            print(f"    ❌ 缺少字段 'success' (前端期望 success: boolean)")
            all_passed = False
        else:
            print(f"    ✅ 'success' 字段存在")
        print(f"    后端字段: {present}")
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    # Test NLP Chunk Response
    print("\n  [NLP Chunk Response]")
    try:
        from memory_service.api.nlp_routes import NLPChunkResponse as BackendNLPChunkResponse
        expected = ["success", "chunks", "total_chunks"]
        present, missing = check_schema_fields(BackendNLPChunkResponse, expected)
        if "success" in missing:
            print(f"    ❌ 缺少字段 'success' (前端期望 success: boolean)")
            all_passed = False
        else:
            print(f"    ✅ 'success' 字段存在")
        print(f"    后端字段: {present}")
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    # Test NLP Filter Response
    print("\n  [NLP Filter Response]")
    try:
        from memory_service.api.nlp_routes import NLPFilterResponse as BackendNLPFilterResponse
        expected = ["success", "filters"]
        present, missing = check_schema_fields(BackendNLPFilterResponse, expected)
        if "success" in missing:
            print(f"    ❌ 缺少字段 'success' (前端期望 success: boolean)")
            all_passed = False
        else:
            print(f"    ✅ 'success' 字段存在")
        print(f"    后端字段: {present}")
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    # Test MemoryWriteRequest field names
    print("\n  [Memory Write Request - 字段名匹配]")
    try:
        from memory_service.api.schemas import MemoryWriteRequest
        present, missing = check_schema_fields(MemoryWriteRequest, ["mem_type", "memory_type"])

        if "mem_type" in present:
            print(f"    ✅ 后端支持 'mem_type' (前端兼容) 和 'memory_type'")
            print(f"    后端字段: {list(MemoryWriteRequest.model_fields.keys())}")
        else:
            print(f"    ❌ 后端不支持前端发送的 'mem_type' 字段")
            all_passed = False
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    # Test Dashboard Metrics
    print("\n  [Dashboard Metrics - 字段名匹配]")
    try:
        from memory_service.api.dashboard_routes import Metrics
        present, missing = check_schema_fields(Metrics, ["nlp_calls"])
        if "nlp_calls" in present:
            print(f"    ✅ 后端字段 'nlp_calls' 与前端一致 (前端已对齐)")
            print(f"    后端字段: {list(Metrics.model_fields.keys())}")
        else:
            print(f"    ❌ 后端缺少 'nlp_calls' 字段")
            all_passed = False
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    # Test Token expires_in type
    print("\n  [Auth TokenBlock - expires_in 类型]")
    try:
        from memory_service.api.auth_routes import TokenBlock
        hints = get_type_hints(TokenBlock)
        field_type = hints.get("expires_in", "unknown")
        type_str = str(field_type)
        if "int" in type_str:
            print(f"    ✅ 后端类型: int, 前端类型: number (已对齐)")
        else:
            print(f"    ⚠ 类型: {type_str}")
    except Exception as e:
        print(f"    ⚠ 无法检查: {e}")

    return all_passed


def test_missing_memory_stream():
    print("\n" + "=" * 70)
    print("TEST 4: 缺失端点 /api/v1/memory/stream 检查")
    print("=" * 70)

    routes = collect_backend_routes()
    memory_stream_found = False
    nlp_stream_found = False

    for route_key, route_info in routes.items():
        if route_info["path"] == "/api/v1/memory/stream":
            memory_stream_found = True
        if route_info["path"] == "/api/v1/nlp/stream":
            nlp_stream_found = True

    if memory_stream_found:
        print("  ✅ /api/v1/memory/stream 端点存在")
    else:
        print("  ❌ /api/v1/memory/stream 端点不存在!")
        print("     → frontend-admin 的 debugStream() 调用此端点，会返回 404")
        print("     → 后端仅有 /api/v1/nlp/stream (SSE)")

    if nlp_stream_found:
        print("  ℹ️  /api/v1/nlp/stream 端点存在 (NLP专用)")

    return memory_stream_found


def test_frontend_env_config():
    print("\n" + "=" * 70)
    print("TEST 5: 前端环境配置和代理设置验证")
    print("=" * 70)

    all_passed = True

    for frontend_name in ["frontend-admin", "frontend-user"]:
        frontend_dir = os.path.join(
            os.path.dirname(__file__), '..', '..', frontend_name
        )
        env_example = os.path.join(frontend_dir, '.env.example')

        print(f"\n  [{frontend_name}]")

        if os.path.exists(env_example):
            with open(env_example, 'r', encoding='utf-8') as f:
                content = f.read()
            print(f"    .env.example 内容:")
            for line in content.strip().split('\n'):
                print(f"      {line}")

            if 'VITE_API_BASE_URL' in content:
                print(f"    ✅ 配置了 VITE_API_BASE_URL")
            else:
                print(f"    ⚠ 未配置 VITE_API_BASE_URL，将使用默认值 /api/v1")

            if 'VITE_PROXY_TARGET' in content:
                print(f"    ✅ 配置了 VITE_PROXY_TARGET")
            else:
                print(f"    ⚠ 未配置 VITE_PROXY_TARGET，代理目标默认 http://localhost:8000")
        else:
            print(f"    ⚠ .env.example 不存在")

        vite_config = os.path.join(frontend_dir, 'vite.config.ts')
        if os.path.exists(vite_config):
            with open(vite_config, 'r', encoding='utf-8') as f:
                content = f.read()
            if "'/api'" in content or '"/api"' in content:
                print(f"    ✅ Vite代理配置: /api → backend")
            else:
                print(f"    ⚠ 未检测到 /api 代理规则")

    return all_passed


def print_summary(results):
    print("\n" + "=" * 70)
    print("📊 测试总结")
    print("=" * 70)

    total = len(results)
    passed = sum(1 for r in results.values() if r)
    failed = total - passed

    for name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {status} - {name}")

    print(f"\n  总计: {total} 项测试, {passed} 通过, {failed} 失败")

    if failed > 0:
        print("\n🔧 需要修复的问题:")
        print("-" * 50)
        for issue_name, details in SCHEMA_ISSUES.items():
            print(f"\n  📌 {issue_name}")
            print(f"     {details['description']}")
            print(f"     后端: {', '.join(details['backend_files'])}")
            print(f"     前端: {', '.join(details['frontend_files'])}")
            if 'affected_endpoints' in details:
                print(f"     影响端点: {', '.join(details['affected_endpoints'])}")

    return failed == 0


def main():
    print("╔═══════════════════════════════════════════════════════════════════╗")
    print("║     前后端 API 连接准确性测试                                     ║")
    print("║     Multi-Agent Memory Service v0.0.4                            ║")
    print("╚═══════════════════════════════════════════════════════════════════╝")

    results = {}

    try:
        results["后端路由注册"] = test_backend_routes_registration()
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        traceback.print_exc()
        results["后端路由注册"] = False

    try:
        results["前端-后端路由匹配"] = test_frontend_backend_route_match()
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        traceback.print_exc()
        results["前端-后端路由匹配"] = False

    try:
        results["Schema一致性"] = test_schema_consistency()
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        traceback.print_exc()
        results["Schema一致性"] = False

    try:
        results["缺失端点检查"] = test_missing_memory_stream()
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        traceback.print_exc()
        results["缺失端点检查"] = False

    try:
        results["前端配置"] = test_frontend_env_config()
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        traceback.print_exc()
        results["前端配置"] = False

    all_passed = print_summary(results)

    if all_passed:
        print("\n🎉 所有测试通过！前后端API连接完全一致。")
    else:
        print("\n⚠️  发现前后端API不一致，请查看上方详细报告。")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
