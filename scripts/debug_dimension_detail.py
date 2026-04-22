"""
展示同一查询在三个长期维度中各自存储和返回的原始信息。
验证：向量语义够不够丰富、SQL关系够不够明确、Neo4j图谱够不够清晰。
"""
import asyncio
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx

BASE = "http://localhost:8000"
NAMESPACE = "timing-v6"
AGENT = "test-agent"


async def main():
    client = httpx.AsyncClient(base_url=BASE, timeout=120)
    r = await client.post("/api/v1/auth/login", json={"username": "e2e_tester", "password": "TestPass123!"})
    token = r.json()["tokens"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 选 3 条代表性查询
    queries = [
        ("UR10e协作机器人力控灵敏度", "Q25 工业机器人"),
        ("一号产线的主站PLC是什么型号，扫描周期多少", "Q04 PLC与控制"),
        ("数控系统和伺服驱动在五轴加工中怎么配合", "Q36 跨域"),
    ]

    for query_text, label in queries:
        print("\n" + "=" * 80)
        print(f"  查询: {query_text}")
        print(f"  标签: {label}")
        print("=" * 80)

        for layer in ["long_term_vector", "long_term_relational", "long_term_graph", "mid_term", "short_term"]:
            r = await client.post(
                "/api/v1/memory/recall",
                json={
                    "query": query_text,
                    "namespace": NAMESPACE,
                    "agent_id": AGENT,
                    "limit": 8,
                    "layers": [layer],
                },
                headers=headers,
            )
            data = r.json()
            total = data.get("total", 0)
            memcubes = data.get("memcubes", [])

            layer_cn = {
                "long_term_vector": "向量层 (Qdrant — 语义相似度 + payload)",
                "long_term_relational": "关系层 (PG Facts — SPO三元组)",
                "long_term_graph": "图谱层 (Neo4j — 实体关系图)",
                "mid_term": "中期日志层 (PG Log — 原文+NLP标注)",
                "short_term": "短期缓存层 (Redis — key-value)",
            }.get(layer, layer)

            print(f"\n  {'─' * 70}")
            print(f"  【{layer_cn}】  total={total}")
            print(f"  {'─' * 70}")

            if total == 0:
                print("    (无命中)")
                continue

            for i, mc in enumerate(memcubes):
                meta = mc.get("metadata", {})
                reason = meta.get("reason", "?")
                score = meta.get("score", "N/A")
                content_dict = mc.get("content", {}) if isinstance(mc.get("content"), dict) else {}

                orig_text = content_dict.get("original_text", "")
                entities = content_dict.get("entities", [])
                keywords_list = meta.get("keywords", [])
                layer_tag = meta.get("_layer", meta.get("layer", "?"))

                # 每层特有的信息
                print(f"\n    #{i+1} via={reason}  score={score}  layer={layer_tag}")

                if layer == "long_term_vector":
                    # 向量层：语义相似度 + payload 丰富度
                    print(f"    原文: {orig_text[:120]}")
                    print(f"    payload.entities: {entities}")
                    print(f"    payload.keywords: {keywords_list}")
                    print(f"    payload.importance_score: {meta.get('importance_score', '?')}")
                    print(f"    payload.type: {meta.get('type', '?')}")
                    # 额外字段
                    extra_keys = [k for k in meta if k not in ("reason", "score", "_layer", "layer", "keywords", "importance_score", "type")]
                    if extra_keys:
                        print(f"    额外payload字段: {extra_keys}")

                elif layer == "long_term_relational":
                    # 关系层：SPO 三元组
                    print(f"    原文: {orig_text[:120]}")
                    # 从 metadata 里提取三元组信息
                    subject = meta.get("subject", "?")
                    predicate = meta.get("predicate", "?")
                    obj = meta.get("object", "?")
                    confidence = meta.get("confidence", "?")
                    fact_id = meta.get("fact_id", "?")
                    print(f"    SPO三元组: {subject} --[{predicate}]--> {obj}")
                    print(f"    fact_id={fact_id}  confidence={confidence}")
                    if entities:
                        print(f"    entities: {entities}")

                elif layer == "long_term_graph":
                    # 图谱层：节点 + 边 + 邻居 + 路径
                    node_name = orig_text  # graph 层的 content 通常是节点名
                    labels = meta.get("labels", [])
                    neighbors = meta.get("neighbors", [])
                    relationships = meta.get("relationships", [])
                    path_info = meta.get("path", None)
                    print(f"    节点名: {node_name}")
                    print(f"    标签: {labels}")
                    if relationships:
                        print(f"    关系边 ({len(relationships)}):")
                        for rel in relationships[:8]:
                            print(f"      - {rel.get('target', '?')} [{rel.get('rel_type', '?')}]")
                    if path_info:
                        print(f"    路径发现: {path_info}")

                elif layer == "mid_term":
                    print(f"    原文: {orig_text[:120]}")
                    print(f"    entities: {entities}")
                    event_id = meta.get("event_id", "?")
                    event_type = meta.get("event_type", "?")
                    print(f"    event_id={event_id}  event_type={event_type}")

    await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
