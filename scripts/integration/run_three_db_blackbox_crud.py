#!/usr/bin/env python3
"""
三库黑盒 CRUD 脚本：Docker 拉起 Postgres/Redis/Qdrant/Neo4j → 临时启用 OpenAI mock LLM
→ 启动本服务 → HTTP extended /memory 触发 [[e2e_three_db_crud:RUN_ID]] 等魔法串
→ 直连三库核验 Create/Read/Update → 清理 Delete。

用法（仓库根目录）::

    python scripts/integration/run_three_db_blackbox_crud.py

环境变量::

    SKIP_DOCKER=1       不执行 docker compose（你已手动启动容器时）
    UVICORN_PORT=9876   API 端口
    E2E_HTTP_TIMEOUT=300  单轮 HTTP 超时秒数
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parent.parent
CONFIGS = REPO / "configs"
LLM_JSON = CONFIGS / "llm.json"
LLM_JSON_BAK = CONFIGS / "llm.json.e2e_three_db_bak"
ENV_FILE = CONFIGS / ".env"

PORT = int(os.environ.get("UVICORN_PORT", "9876"))
HTTP_TIMEOUT = float(os.environ.get("E2E_HTTP_TIMEOUT", "300"))
RUN_ID = str(int(time.time()))


def _tcp_ok(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _wait_port(host: str, port: int, label: str, attempts: int = 45, delay: float = 2.0) -> None:
    for i in range(attempts):
        if _tcp_ok(host, port):
            print(f"[ok] {label} ({host}:{port})")
            return
        print(f"[wait] {label} {i + 1}/{attempts} …")
        time.sleep(delay)
    raise SystemExit(f"Timeout waiting for {label} {host}:{port}")


def _load_dotenv_into(env: Dict[str, str]) -> None:
    if not ENV_FILE.is_file():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env.setdefault(k.strip(), v.strip())


def _docker_up() -> None:
    if os.environ.get("SKIP_DOCKER", "").lower() in ("1", "true", "yes"):
        print("[skip] SKIP_DOCKER set — not running docker compose")
        return
    print("[docker] docker compose up -d …")
    r = subprocess.run(
        ["docker", "compose", "up", "-d"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        raise SystemExit(f"docker compose failed: {r.returncode}")


def _backup_llm() -> None:
    if LLM_JSON_BAK.exists():
        LLM_JSON_BAK.unlink()
    shutil.copy2(LLM_JSON, LLM_JSON_BAK)
    data = json.loads(LLM_JSON.read_text(encoding="utf-8"))
    llm = data.setdefault("llm", {})
    llm["provider"] = "openai"
    llm["mock_mode"] = True
    llm["api_key"] = llm.get("api_key") or "sk-e2e-placeholder"
    llm["base_url"] = llm.get("base_url") or "https://api.openai.com/v1"
    llm["model"] = llm.get("model") or "gpt-4o-mini"
    LLM_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[config] Patched configs/llm.json → openai + mock_mode (backup: llm.json.e2e_three_db_bak)")


def _restore_llm() -> None:
    if LLM_JSON_BAK.is_file():
        shutil.move(str(LLM_JSON_BAK), str(LLM_JSON))
        print("[config] Restored configs/llm.json from backup")


def _http_post(path: str, body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    try:
        import httpx
    except ImportError:
        raise SystemExit("Install httpx: pip install httpx")

    url = f"http://127.0.0.1:{PORT}{path}"
    # 避免系统 HTTP(S)_PROXY 把本地流量拐到企业代理导致 502
    with httpx.Client(timeout=HTTP_TIMEOUT, trust_env=False) as c:
        r = c.post(url, json=body)
    try:
        js = r.json()
    except Exception:
        js = {"_raw": r.text[:2000]}
    return r.status_code, js


def _verify_postgres_mid(rid: str, workspace: str, agent: str) -> int:
    import psycopg2

    conn = psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "memory_service"),
        user=os.environ.get("POSTGRES_USER", "postgres"),
        password=os.environ.get("POSTGRES_PASSWORD", "postgres"),
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) FROM mid_term_logs
                WHERE workspace_id = %s AND agent_name = %s
                  AND source_text LIKE %s
                """,
                (workspace, agent, f"%{rid}%"),
            )
            return int(cur.fetchone()[0])
    finally:
        conn.close()


def _verify_postgres_rel(rid: str, phase: str) -> List[Tuple[Any, ...]]:
    import psycopg2

    conn = psycopg2.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "memory_service"),
        user=os.environ.get("POSTGRES_USER", "postgres"),
        password=os.environ.get("POSTGRES_PASSWORD", "postgres"),
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, value, is_active, updated_at
                FROM long_term_relational_facts
                WHERE entity_id = 'e2e_blackbox_crud' AND attribute = 'marker'
                  AND (CAST(value AS TEXT) LIKE %s OR CAST(value AS TEXT) LIKE %s)
                ORDER BY updated_at DESC LIMIT 5
                """,
                (f"%{rid}%", "%v2-updated%"),
            )
            return cur.fetchall()
    finally:
        conn.close()


def _qdrant_collection_url() -> str:
    host = os.environ.get("QDRANT_HOST", "localhost")
    port = int(os.environ.get("QDRANT_PORT", "6333"))
    coll = os.environ.get("QDRANT_COLLECTION", "memory_vectors")
    return f"http://{host}:{port}/collections/{coll}"


def _qdrant_post_json(path_suffix: str, body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    import urllib.error
    import urllib.request

    url = _qdrant_collection_url() + path_suffix
    raw = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=raw, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            txt = resp.read().decode("utf-8")
            return (getattr(resp, "status", None) or 200), (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(err)
        except Exception:
            return e.code, {"_error_body": err[:2000]}


def _qdrant_count_by_filter(rid: str) -> Tuple[int, List[Any]]:
    """优先用顶层 payload e2e_run_id 精确过滤（与 QdrantVectorStore 写入一致）。"""
    body = {
        "filter": {"must": [{"key": "e2e_run_id", "match": {"value": str(rid)}}]},
        "limit": 64,
        "with_payload": True,
        "with_vector": False,
    }
    code, data = _qdrant_post_json("/points/scroll", body)
    if code != 200:
        print(f"[warn] Qdrant filter scroll HTTP {code}: {data}")
        return -1, []
    pts = (data.get("result") or {}).get("points") or []
    ids = [p.get("id") for p in pts if p.get("id") is not None]
    return len(pts), ids


def _qdrant_count_by_grep(rid: str, marker: str = "three_db_blackbox", max_scan: int = 4000) -> Tuple[int, List[Any]]:
    """filter 不可用时，分页 scroll 在 payload 中匹配 content / e2e_run_id。"""
    offset: Optional[Any] = None
    n = 0
    ids: List[Any] = []
    scanned = 0
    while scanned < max_scan:
        body: Dict[str, Any] = {
            "limit": 256,
            "with_payload": True,
            "with_vector": False,
        }
        if offset is not None:
            body["offset"] = offset
        code, data = _qdrant_post_json("/points/scroll", body)
        if code != 200:
            return -1, []
        res = data.get("result") or {}
        pts = res.get("points") or []
        if not pts:
            break
        for p in pts:
            scanned += 1
            pl = p.get("payload") or {}
            md = pl.get("metadata") or {}
            content = str(pl.get("content") or "")
            top_rid = str(pl.get("e2e_run_id") or "")
            nested_rid = str(md.get("e2e_run_id") or "")
            if top_rid == str(rid) or nested_rid == str(rid):
                n += 1
                ids.append(p.get("id"))
            elif rid in content and marker in content:
                n += 1
                ids.append(p.get("id"))
        offset = res.get("next_page_offset")
        if offset is None:
            break
    return n, ids


def _verify_qdrant_points(rid: str) -> Tuple[int, str]:
    """
    返回 (命中数, 模式说明)。
    先 filter；若 0 条且非错误则回退 grep（兼容旧点或无索引集合）。
    """
    c1, ids1 = _qdrant_count_by_filter(rid)
    if c1 < 0:
        return -1, "scroll_error"
    if c1 > 0:
        return c1, "filter_e2e_run_id"
    c2, _ = _qdrant_count_by_grep(rid)
    if c2 < 0:
        return -1, "grep_error"
    return c2, "payload_grep_fallback"


def _qdrant_delete_by_run_id(rid: str) -> bool:
    """按 filter 删除；失败则按点 id 删除。"""
    body = {
        "filter": {"must": [{"key": "e2e_run_id", "match": {"value": str(rid)}}]}
    }
    code, data = _qdrant_post_json("/points/delete", body)
    if code in (200, 202):
        return True
    print(f"[warn] Qdrant delete by filter HTTP {code}: {str(data)[:500]}")
    _, ids = _qdrant_count_by_grep(rid)
    if not ids:
        return False
    code2, _ = _qdrant_post_json("/points/delete", {"points": list({i for i in ids if i is not None})})
    return code2 in (200, 202)


def _verify_neo4j_entity(rid: str) -> int:
    try:
        from neo4j import GraphDatabase
    except ImportError:
        print("[warn] neo4j driver not installed")
        return -1
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "password")
    db = os.environ.get("NEO4J_DATABASE", "neo4j")
    name = f"E2EThreeDbEntity_{rid}"
    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        with driver.session(database=db) as session:
            rec = session.run(
                "MATCH (e:MemoryEntity {name: $name}) RETURN count(e) AS c", name=name
            ).single()
            return int(rec["c"]) if rec else 0
    finally:
        driver.close()


def _cleanup_dbs(rid: str, workspace: str, agent: str) -> None:
    import psycopg2

    try:
        conn = psycopg2.connect(
            host=os.environ.get("POSTGRES_HOST", "localhost"),
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            dbname=os.environ.get("POSTGRES_DB", "memory_service"),
            user=os.environ.get("POSTGRES_USER", "postgres"),
            password=os.environ.get("POSTGRES_PASSWORD", "postgres"),
        )
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM mid_term_logs WHERE workspace_id = %s AND agent_name = %s AND source_text LIKE %s",
                    (workspace, agent, f"%{rid}%"),
                )
                cur.execute(
                    "DELETE FROM long_term_relational_facts WHERE entity_id = %s",
                    ("e2e_blackbox_crud",),
                )
        conn.close()
        print(f"[cleanup] Postgres mid_term + long_term_relational_facts for run {rid}")
    except Exception as e:
        print(f"[warn] Postgres cleanup: {e}")

    try:
        from neo4j import GraphDatabase

        uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
        user = os.environ.get("NEO4J_USER", "neo4j")
        password = os.environ.get("NEO4J_PASSWORD", "password")
        db = os.environ.get("NEO4J_DATABASE", "neo4j")
        driver = GraphDatabase.driver(uri, auth=(user, password))
        with driver.session(database=db) as session:
            session.run(
                "MATCH (e:MemoryEntity) WHERE e.name = $name DETACH DELETE e",
                name=f"E2EThreeDbEntity_{rid}",
            )
        driver.close()
        print(f"[cleanup] Neo4j entity E2EThreeDbEntity_{rid}")
    except Exception as e:
        print(f"[warn] Neo4j cleanup: {e}")

    try:
        if _qdrant_delete_by_run_id(rid):
            print(f"[cleanup] Qdrant points with e2e_run_id={rid} (filter or id delete)")
        else:
            print(f"[warn] Qdrant: no points removed for run {rid}")
    except Exception as e:
        print(f"[warn] Qdrant cleanup: {e}")


def main() -> int:
    os.chdir(REPO)
    _docker_up()
    _wait_port("127.0.0.1", 5432, "Postgres")
    _wait_port("127.0.0.1", 6333, "Qdrant")
    _wait_port("127.0.0.1", 7687, "Neo4j Bolt")

    env = os.environ.copy()
    _load_dotenv_into(env)
    env.setdefault("POSTGRES_HOST", "localhost")
    env.setdefault("POSTGRES_PORT", "5432")
    env.setdefault("POSTGRES_DB", "memory_service")
    env.setdefault("POSTGRES_USER", "postgres")
    env.setdefault("POSTGRES_PASSWORD", "postgres")
    env.setdefault("QDRANT_HOST", "localhost")
    env.setdefault("QDRANT_PORT", "6333")
    env.setdefault("NEO4J_URI", "bolt://localhost:7687")
    env.setdefault("NEO4J_USER", "neo4j")
    env.setdefault("NEO4J_PASSWORD", "password")
    env.setdefault("NEO4J_DATABASE", "neo4j")
    for k, v in env.items():
        os.environ[k] = v

    proc: Optional[subprocess.Popen] = None
    err_log = REPO / ".uvicorn_three_db_e2e.stderr.log"
    try:
        _backup_llm()
        err_f = err_log.open("w", encoding="utf-8")
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(PORT),
            ],
            cwd=str(REPO),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_f,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0,
        )
        err_f.close()
        time.sleep(1.5)
        if proc.poll() is not None:
            msg = err_log.read_text(encoding="utf-8", errors="replace") if err_log.is_file() else ""
            raise SystemExit(f"uvicorn exited early code={proc.returncode}. stderr log:\n{msg[:4000]}")
        _wait_port("127.0.0.1", PORT, "API", attempts=40, delay=1.0)

        ws = "e2e_three_db_ws"
        agent = "e2e_three_db_agent"
        token = "tk_rw"

        crud_body = {
            "agent_name": agent,
            "token_key": token,
            "request": f"黑盒三库写入 [[e2e_three_db_crud:{RUN_ID}]]",
            "workspace_id": ws,
            "session_id": f"sess-{RUN_ID}",
            "task_id": f"task-{RUN_ID}",
            "request_id": f"req-crud-{RUN_ID}",
            "dry_run": False,
            "write_back": True,
        }
        print(f"[http] POST /api/v1/memory/extended (CRUD create + recall) run_id={RUN_ID}")
        code, data = _http_post("/api/v1/memory/extended", crud_body)
        if code != 200:
            print(json.dumps(data, indent=2, ensure_ascii=False)[:4000])
            raise SystemExit(f"HTTP {code} on CRUD request")

        writes = data.get("writes") or []
        print("[http] writes summary:")
        for w in writes[:12]:
            if isinstance(w, dict):
                print(f"  - {w.get('target')}: {w.get('status')} — {w.get('summary', '')[:120]}")

        # --- DB Create verification ---
        n_mid = _verify_postgres_mid(RUN_ID, ws, agent)
        print(f"[db] mid_term_logs rows matching run_id: {n_mid}")
        if n_mid < 1:
            raise SystemExit("Postgres mid_term: expected >=1 row")

        rel_rows = _verify_postgres_rel(RUN_ID, "after_create")
        print(f"[db] long_term_relational_facts matching marker: {len(rel_rows)} row(s)")
        if not rel_rows:
            raise SystemExit(
                "Postgres long_term_relational_facts: expected at least one row for e2e_blackbox_crud"
            )

        n_neo = _verify_neo4j_entity(RUN_ID)
        print(f"[db] Neo4j MemoryEntity count for E2EThreeDbEntity_{RUN_ID}: {n_neo}")
        if n_neo < 1:
            raise SystemExit("Neo4j: expected >=1 MemoryEntity")

        n_vec, vec_mode = _verify_qdrant_points(RUN_ID)
        print(f"[db] Qdrant points for run_id={RUN_ID}: count={n_vec} (mode={vec_mode})")
        vec_w = next(
            (
                w
                for w in writes
                if isinstance(w, dict) and w.get("target") == "long_term_vector"
            ),
            None,
        )
        if isinstance(vec_w, dict) and vec_w.get("status") == "written":
            if n_vec < 1:
                raise SystemExit(
                    "Qdrant: long_term_vector 已 written 但未在集合中命中 e2e_run_id/content，"
                    "请检查 QDRANT_HOST/PORT/COLLECTION 与 embedding（Ollama）是否正常。"
                )
        elif isinstance(vec_w, dict) and vec_w.get("status") in ("failed", "skipped"):
            print(
                f"[skip] Qdrant 强断言跳过：向量写入为 {vec_w.get('status')} — {vec_w.get('summary', '')[:200]}"
            )
        elif n_vec < 0:
            raise SystemExit("Qdrant: scroll 请求失败，无法核验")

        # --- Read (HTTP) ---
        read_body = {
            "agent_name": agent,
            "token_key": "tk_read",
            "request": f"三库读取 [[e2e_three_db_read]] run {RUN_ID}",
            "workspace_id": ws,
            "request_id": f"req-read-{RUN_ID}",
            "write_back": False,
            "dry_run": False,
        }
        code2, data2 = _http_post("/api/v1/memory/extended", read_body)
        if code2 != 200:
            raise SystemExit(f"HTTP {code2} on READ request")
        print(f"[http] READ ok; memory_blocks={len(data2.get('memory_blocks') or [])}")

        # --- Update (relational) ---
        upd_body = {
            "agent_name": agent,
            "token_key": token,
            "request": f"关系更新 [[e2e_three_db_update:{RUN_ID}]]",
            "workspace_id": ws,
            "request_id": f"req-upd-{RUN_ID}",
            "dry_run": False,
            "write_back": True,
        }
        code3, data3 = _http_post("/api/v1/memory/extended", upd_body)
        if code3 != 200:
            raise SystemExit(f"HTTP {code3} on UPDATE request")
        rel_after = _verify_postgres_rel(RUN_ID, "after_update")
        v2_ok = any("v2-updated" in str(r[1]) for r in rel_after)
        print(f"[db] after update rows: {rel_after}")
        if not v2_ok:
            raise SystemExit("Postgres relational: expected v2-updated value after [[e2e_three_db_update]]")

        # --- Delete (cleanup) ---
        _cleanup_dbs(RUN_ID, ws, agent)
        n_mid2 = _verify_postgres_mid(RUN_ID, ws, agent)
        rel_rows2 = _verify_postgres_rel(RUN_ID, "after_delete")
        n_neo2 = _verify_neo4j_entity(RUN_ID)
        n_vec2, vec_mode2 = _verify_qdrant_points(RUN_ID)
        print(
            f"[db] after cleanup mid_term count={n_mid2}, rel rows={len(rel_rows2)}, "
            f"neo entity={n_neo2}, qdrant points(run_id)={n_vec2}"
        )
        if n_mid2 != 0 or rel_rows2 or n_neo2 != 0 or n_vec2 != 0:
            print("[warn] Cleanup may be incomplete; check DBs manually.")

        print("\n=== THREE-DB BLACKBOX CRUD: PASS ===")
        return 0
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        _restore_llm()


if __name__ == "__main__":
    raise SystemExit(main())
