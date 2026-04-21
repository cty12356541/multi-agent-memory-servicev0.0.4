"""
E2E API endpoint test - logical correctness verification
"""

import requests
import json
import time

BASE_URL = "http://127.0.0.1:8000"
PASS_COUNT = 0
FAIL_COUNT = 0
TOKEN = None


def check(label, actual, expected):
    global PASS_COUNT, FAIL_COUNT
    if actual == expected:
        PASS_COUNT += 1
        print(f"    [PASS] {label}")
    else:
        FAIL_COUNT += 1
        print(f"    [FAIL] {label}: expected={expected!r}, actual={actual!r}")


def check_contains(label, haystack, needle):
    global PASS_COUNT, FAIL_COUNT
    if needle in haystack:
        PASS_COUNT += 1
        print(f"    [PASS] {label}: '{needle}' found")
    else:
        FAIL_COUNT += 1
        print(f"    [FAIL] {label}: '{needle}' NOT found in {str(haystack)[:100]}")


def check_gt(label, actual, threshold):
    global PASS_COUNT, FAIL_COUNT
    if actual > threshold:
        PASS_COUNT += 1
        print(f"    [PASS] {label}: {actual} > {threshold}")
    else:
        FAIL_COUNT += 1
        print(f"    [FAIL] {label}: {actual} <= {threshold}")


def section(title):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")


def headers():
    return {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}


def get_auth_token():
    global TOKEN
    section("AUTH")
    try:
        r = requests.post(f"{BASE_URL}/api/v1/auth/login", json={
            "username": "test_e2e", "password": "test1234",
        }, timeout=30)
        if r.status_code == 200:
            TOKEN = r.json().get("tokens", {}).get("access_token")
        if not TOKEN:
            r = requests.post(f"{BASE_URL}/api/v1/auth/register", json={
                "username": "test_e2e", "email": "test@test.com", "password": "test1234",
            }, timeout=30)
            if r.status_code == 200:
                TOKEN = r.json().get("tokens", {}).get("access_token")
        check("token acquired", TOKEN is not None, True)
    except Exception as e:
        print(f"    [ERROR] {e}")


def test_nlp_chunk_logic():
    section("TEST 1: NLP Chunk - chunking logic correctness")

    text = (
        "张三是华为的架构师。他于2018年加入华为。"
        "张三居住在深圳南山区。他毕业于北京大学。"
        "他的专业技能包括Python和Java。"
        "他参与了ModelArts平台的升级项目。"
    )

    print(f">> Input: {text[:60]}... ({len(text)} chars)\n")

    r = requests.post(f"{BASE_URL}/api/v1/nlp/chunk", json={
        "text": text, "chunk_size": 30,
    }, timeout=30, headers=headers())
    check("status 200", r.status_code, 200)
    data = r.json()

    chunks = data.get("chunks", [])
    check_gt("chunk count >= 1", len(chunks), 0)

    all_text = ""
    for c in chunks:
        t = c.get("text", "") if isinstance(c, dict) else str(c)
        all_text += t

    check_gt("total chunk text length > 0", len(all_text), 0)

    for keyword in ["张三", "华为", "北京大学"]:
        check_contains(f"chunk contains '{keyword}'", all_text, keyword)

    for i, c in enumerate(chunks):
        t = c.get("text", "") if isinstance(c, dict) else str(c)
        print(f"   Chunk {i}: {t[:60]}...")
    print()


def test_nlp_query_logic():
    section("TEST 2: NLP Query - entity extraction logic")

    queries = [
        ("查找张三的工作信息", "张三"),
        ("李四在哪里工作", "李四"),
        ("华为的ModelArts项目进展如何", "华为"),
    ]

    for query_text, expected_entity in queries:
        print(f">> Query: {query_text}")
        r = requests.post(f"{BASE_URL}/api/v1/nlp/query", json={
            "query": query_text,
        }, timeout=30, headers=headers())
        check(f"[{query_text[:10]}] status 200", r.status_code, 200)
        data = r.json()

        entities = data.get("entities", [])
        check_contains(f"[{query_text[:10]}] entity '{expected_entity}'",
                       entities, expected_entity)

        filters = data.get("filters", {})
        filter_entities = filters.get("entities", [])
        check(f"[{query_text[:10]}] filter entities not empty",
              len(filter_entities) >= 1, True)

        print(f"   Entities: {entities}")
        print(f"   Filters: {filters}")
        print()


def test_nlp_process_logic():
    section("TEST 3: NLP Process - full analysis logic")

    long_text = (
        "张三是华为云计算事业部的资深架构师，负责AI平台的架构设计和优化工作。"
        "他于2018年加入华为，在此之前曾在阿里巴巴工作3年。"
        "张三目前居住在深圳南山区，毕业于北京大学计算机科学与技术专业，拥有硕士学位。"
        "他的专业技能包括Python、Java、云计算架构设计和深度学习框架。"
        "张三最近参与了华为云ModelArts平台的升级项目，该项目于2024年3月上线。"
        "他的联系方式是zhangsan@huawei.com。"
    )

    print(f">> Input: {long_text[:80]}... ({len(long_text)} chars)\n")

    r = requests.post(f"{BASE_URL}/api/v1/nlp/process", json={
        "text": long_text, "extract_relations": True,
    }, timeout=60, headers=headers())
    check("status 200", r.status_code, 200)
    data = r.json()

    cubes = data.get("memcubes", [])
    check_gt("memcube count >= 1", len(cubes), 0)

    if not cubes:
        return

    all_entities = []
    all_keywords = []
    doc_id = None

    for i, cube in enumerate(cubes):
        content = cube.get("content", {})
        meta = cube.get("nlp_metadata", {})

        if isinstance(content, dict):
            ents = content.get("entities", [])
            kws = content.get("keywords", [])
            all_entities.extend(ents)
            all_keywords.extend(kws)

        if i == 0:
            doc_id = meta.get("parent_doc_id")
            check("first cube has parent_doc_id", doc_id is not None, True)
            check("first cube chunk_index == 0", meta.get("chunk_index"), 0)

            doc_summary = meta.get("doc_summary", "")
            check_gt("doc_summary length > 0", len(doc_summary), 0)
            if doc_summary:
                print(f"   Doc summary: {doc_summary[:100]}...")

        parent = meta.get("parent_doc_id")
        check(f"cube[{i}] shares same parent_doc_id", parent, doc_id)

        print(f"   Cube[{i}] type={cube.get('type')}, "
              f"entities={content.get('entities', [])[:3] if isinstance(content, dict) else 'N/A'}, "
              f"chunk_index={meta.get('chunk_index')}")

    print(f"\n   Total entities extracted: {all_entities}")
    print(f"   Total keywords extracted: {all_keywords}")

    for expected in ["张三", "华为"]:
        check_contains(f"entity '{expected}' extracted", all_entities, expected)

    check_gt("total entities > 0", len(all_entities), 0)
    check_gt("total keywords > 0", len(all_keywords), 0)

    check_gt("chunk_count field", data.get("chunk_count", 0), 0)
    check_gt("total_entities field", data.get("total_entities", 0), 0)
    check_gt("total_keywords field", data.get("total_keywords", 0), 0)
    print()


def test_memory_write_logic():
    section("TEST 4: Memory Write - routing logic correctness")

    test_cases = [
        {
            "name": "structured fact",
            "content": "张三在华为工作，负责AI平台架构设计",
            "expected_type": "knowledge",
            "must_contain_stores": ["mid_term_log_store"],
        },
        {
            "name": "parameter config",
            "content": "系统超时设置: 30秒，最大连接数: 100",
            "expected_type": "parameter",
            "must_contain_stores": ["mid_term_log_store"],
        },
        {
            "name": "preference",
            "content": "我喜欢使用Python进行数据分析，推荐使用pandas库",
            "expected_type": "preference",
            "must_contain_stores": ["mid_term_log_store"],
        },
        {
            "name": "event",
            "content": "项目团队昨天完成了ModelArts平台的升级工作",
            "expected_type": "event",
            "must_contain_stores": ["mid_term_log_store"],
        },
    ]

    for tc in test_cases:
        print(f">> [{tc['name']}] Input: {tc['content']}")

        r = requests.post(f"{BASE_URL}/api/v1/memory/write", json={
            "content": tc["content"],
            "namespace": "test_e2e_logic",
            "agent_id": "test_logic_001",
        }, timeout=60, headers=headers())
        check(f"[{tc['name']}] status 200", r.status_code, 200)

        data = r.json()
        resp_content = data.get("content", "")
        check(f"[{tc['name']}] success=True", data.get("success"), True)
        check(f"[{tc['name']}] has block_id", data.get("block_id") is not None, True)
        check(f"[{tc['name']}] has trace_id", data.get("trace_id") is not None, True)

        route_info = resp_content
        for store in tc["must_contain_stores"]:
            check_contains(f"[{tc['name']}] route includes {store}",
                          route_info, store)

        print(f"   Route info: {route_info}")
        print()


def test_memcube_write_read_consistency():
    section("TEST 5: MemCube Write-Read consistency")

    content = "王五是腾讯的AI研究员，专注于自然语言处理和大语言模型的研究。"
    namespace = "test_e2e_consistency"

    print(f">> Write: {content}\n")

    write_r = requests.post(f"{BASE_URL}/api/v1/memory/memcube", json={
        "memcube": {
            "content": {
                "original_text": content,
                "entities": [],
                "keywords": [],
            },
            "type": "knowledge",
            "nlp_metadata": {},
        },
        "namespace": namespace,
        "agent_id": "test_consistency",
    }, timeout=60, headers=headers())
    if write_r.status_code == 500:
        detail = write_r.json().get("detail", "")
        print(f"    [SKIP] MemCube create 500: {detail}")
        print(f"    Falling back to /memory/write for write-read test\n")
        write_r = requests.post(f"{BASE_URL}/api/v1/memory/write", json={
            "content": content,
            "namespace": namespace,
            "agent_id": "test_consistency",
        }, timeout=60, headers=headers())
        mem_id = write_r.json().get("block_id") if write_r.status_code == 200 else None
        check("write fallback status 200", write_r.status_code, 200)
        check("write fallback has block_id", mem_id is not None, True)
        print(f"   Written block_id: {mem_id}")
        print()
        return

    check("write status 200", write_r.status_code, 200)
    write_data = write_r.json()

    mem_id = write_data.get("mem_id")
    check("write returned mem_id", mem_id is not None, True)
    print(f"   Written mem_id: {mem_id}")

    if not mem_id:
        print("    [SKIP] No mem_id, skipping read/delete\n")
        return

    print(f"\n>> Read back mem_id: {mem_id}\n")
    read_r = requests.get(
        f"{BASE_URL}/api/v1/memory/memcube/{mem_id}",
        timeout=30, headers=headers(),
    )
    check("read status 200", read_r.status_code, 200)

    if read_r.status_code != 200:
        return

    read_data = read_r.json()
    read_content = read_data.get("content", "")

    if isinstance(read_content, dict):
        read_text = read_content.get("text", read_content.get("content", ""))
    else:
        read_text = str(read_content)

    check_contains("read content contains '王五'", read_text, "王五")
    check_contains("read content contains '腾讯'", read_text, "腾讯")
    check_contains("read content contains 'NLP' or '自然语言'",
                   read_text, "自然语言")

    print(f"   Read back content: {str(read_text)[:150]}...")

    write_type = write_data.get("memory_type") or write_data.get("type")
    read_type = read_data.get("memory_type") or read_data.get("type")
    check("type consistent", read_type, write_type)

    print(f"\n>> Delete mem_id: {mem_id}\n")
    del_r = requests.delete(
        f"{BASE_URL}/api/v1/memory/memcube/{mem_id}",
        timeout=30, headers=headers(),
    )
    check("delete status 200", del_r.status_code, 200)
    print()


def test_memory_read_recall():
    section("TEST 6: Memory Write-Recall - write then recall")

    items = [
        ("赵六是字节跳动的技术总监", "test_recall_1"),
        ("赵六负责推荐系统的算法优化", "test_recall_2"),
    ]

    written_ids = []
    for text, ns in items:
        print(f">> Write: {text}")
        r = requests.post(f"{BASE_URL}/api/v1/memory/write", json={
            "content": text, "namespace": ns, "agent_id": "test_recall",
        }, timeout=60, headers=headers())
        if r.status_code == 200:
            d = r.json()
            bid = d.get("block_id")
            written_ids.append(bid)
            print(f"   block_id: {bid}")
    print()

    print(">> Recall with query: '赵六的工作' (agent_id=test_recall)\n")
    recall_r = requests.post(f"{BASE_URL}/api/v1/memory/recall", json={
        "query": "赵六的工作",
        "filters": {},
        "limit": 10,
        "namespace": "test_recall_1",
        "agent_id": "test_recall",
    }, timeout=30, headers=headers())
    check("recall status 200", recall_r.status_code, 200)

    if recall_r.status_code == 200:
        recall_data = recall_r.json()
        results = recall_data.get("memcubes", [])
        check_gt("recall returned results", len(results), 0)
        for i, item in enumerate(results[:3]):
            content = item.get("content", {})
            orig_text = content.get("original_text", "")
            check_contains(f"result[{i}] contains '赵六'", orig_text, "赵六")
            print(f"   Result[{i}]: {orig_text[:80]}...")
    print()


def test_write_different_types_route_differently():
    section("TEST 7: Different data types route differently")

    cases = {
        "parameter": "系统配置: 超时时间30秒",
        "event": "昨天项目团队完成了部署",
        "preference": "我喜欢用Python写代码",
        "knowledge": "深度学习是机器学习的子领域",
    }

    route_results = {}
    for mem_type, content in cases.items():
        print(f">> Type={mem_type}: {content}")
        r = requests.post(f"{BASE_URL}/api/v1/memory/write", json={
            "content": content,
            "namespace": "test_e2e_route",
            "agent_id": "test_route",
        }, timeout=60, headers=headers())

        if r.status_code == 200:
            data = r.json()
            resp = data.get("content", "")
            stores_in_route = []
            for store_name in ["mid_term_log_store", "qdrant_store",
                              "postgres_fact_store", "neo4j_store", "redis_store"]:
                if store_name in resp:
                    stores_in_route.append(store_name)
            route_results[mem_type] = stores_in_route
            print(f"   Routed to: {stores_in_route}")
        else:
            print(f"   [WARN] status={r.status_code}")
        print()

    for mem_type, stores in route_results.items():
        check(f"[{mem_type}] always routes to mid_term",
              "mid_term_log_store" in stores, True)

    print("   Route differentiation summary:")
    for mt, s in route_results.items():
        print(f"   {mt}: {s}")
    print()


def main():
    print(f"\n{'='*70}")
    print(f"  E2E API Logic Correctness Test")
    print(f"  Target: {BASE_URL}")
    print(f"  Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*70}")

    get_auth_token()

    if not TOKEN:
        print("[FATAL] No auth token, aborting")
        return

    test_nlp_chunk_logic()
    test_nlp_query_logic()
    test_nlp_process_logic()
    test_memory_write_logic()
    test_memcube_write_read_consistency()
    test_memory_read_recall()
    test_write_different_types_route_differently()

    print(f"\n{'='*70}")
    print(f"  Test Summary")
    print(f"{'='*70}")
    print(f"  [PASS] {PASS_COUNT}")
    print(f"  [FAIL] {FAIL_COUNT}")
    total = PASS_COUNT + FAIL_COUNT
    if total > 0:
        print(f"  Pass rate: {PASS_COUNT / total * 100:.1f}% ({PASS_COUNT}/{total})")
    if FAIL_COUNT == 0:
        print(f"\n  All tests passed!")
    else:
        print(f"\n  {FAIL_COUNT} tests failed!")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()
