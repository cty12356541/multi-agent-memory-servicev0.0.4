"""
Recall pipeline profiler v2 - 精确分解每一个子阶段计时。

Usage:
  $env:PYTHONPATH="src"; python scripts/dev/recall_profiler.py [query]
  
Modes:
  default   - 直接管线探针（不依赖HTTP服务器）
  http      - HTTP端到端探针（需要服务器运行）
"""
import sys, os, asyncio, time, traceback
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))


class Timer:
    """精确计时器，支持嵌套子阶段"""
    def __init__(self):
        self.stages: list[dict] = []
        self._t0 = 0
        self._current = ""

    def start(self, name: str):
        self._current = name
        self._t0 = time.perf_counter()

    def stop(self, extra: str = "") -> float:
        ms = (time.perf_counter() - self._t0) * 1000
        self.stages.append({"name": self._current, "ms": ms, "extra": extra})
        return ms

    def report(self, title: str = "Breakdown"):
        total = sum(s["ms"] for s in self.stages)
        print(f"\n{'═'*75}")
        print(f"  {title}")
        print(f"  {'Stage':<45s} {'Time':>9s} {'Pct':>7s}")
        print(f"{'─'*75}")
        for s in self.stages:
            pct = s["ms"] / total * 100 if total > 0 else 0
            extra = f"  ({s['extra']})" if s['extra'] else ""
            print(f"  {s['name']:<45s} {s['ms']:>8.1f}ms {pct:>6.1f}%{extra}")
        print(f"{'─'*75}")
        print(f"  {'TOTAL':<45s} {total:>8.1f}ms")
        print(f"{'═'*75}")
        return total


async def profile_direct_pipeline(query: str):
    """
    直接管线探针 - 逐步模拟 recall() 内部流程，精确计时每个子操作。
    同时记录「并行版本」（NLP+Embedding同时）vs「串行版本」的对比。
    """
    from memory_service.services.recall_service_v2 import ImprovedRecallServiceV2
    from memory_service.stores import (
        get_redis_store, get_postgres_log_store,
        get_qdrant_store, get_postgres_fact_store,
        get_neo4j_store,
    )
    from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter
    from memory_service.core.config import get_config
    from nlp.query_processor import QueryProcessor
    from memory_service.utils.keyword_tokenize import extract_keywords
    from memory_service.domain.entities import RecallLayer
    from concurrent.futures import ThreadPoolExecutor

    config = get_config()
    ns = "timing-v6"
    agent = "test-agent"

    T = Timer()

    # ═══ 1. 初始化 stores ═══
    T.start("1_init_embedding_adapter")
    emb_cfg = {
        "model": config.embedding.model if config.embedding else "bge-m3",
        "dimension": config.embedding.dimension if config.embedding else 1024,
        "base_url": "http://127.0.0.1:11434",
        "timeout_seconds": 120,
        "cache_enabled": True,
        "cache_max_size": 2048,
        "cache_ttl_seconds": 3600,
    }
    embedding = OllamaEmbeddingAdapter(emb_cfg)
    T.stop()

    T.start("1a_init_redis")
    redis = get_redis_store()
    T.stop()

    T.start("1b_init_pg_log")
    pg_log = get_postgres_log_store()
    T.stop()

    T.start("1c_init_qdrant")
    qdrant = get_qdrant_store()
    T.stop()

    T.start("1d_init_pg_fact")
    pg_fact = get_postgres_fact_store()
    T.stop()

    T.start("1e_init_neo4j")
    neo4j = get_neo4j_store()
    T.stop()

    svc = ImprovedRecallServiceV2(
        redis_store=redis, postgres_log_store=pg_log, qdrant_store=qdrant,
        postgres_fact_store=pg_fact, neo4j_store=neo4j,
        embedding_adapter=embedding,
    )
    T.report("Phase 0: Initialization")

    # ═══ 2. NLP + Embedding (串行测量) ═══
    T2 = Timer()

    # 2a: NLP processing
    T2.start("2a_nlp_query_processing")
    processor = QueryProcessor()
    nlp_result = processor.process(query)
    T2.stop(f"entities={len(nlp_result.get('entities',[]))} actions={len(nlp_result.get('actions',[]))}")

    # 2b: Embedding (cold - first time)
    T2.start("2b_embedding_cold")
    query_vector = await embedding.embed_text(query)
    T2.stop(f"dim={len(query_vector) if query_vector else 0}")

    # 2c: Embedding (warm - cached)
    T2.start("2c_embedding_warm_cached")
    query_vector2 = await embedding.embed_text(query)
    T2.stop()

    # 2d: NLP + Embedding 并行
    T2.start("2d_nlp_plus_embed_parallel")
    loop = asyncio.get_event_loop()
    executor = ThreadPoolExecutor(max_workers=2)
    nlp_coro = loop.run_in_executor(executor, lambda: QueryProcessor().process(query))
    emb_coro = embedding.embed_text(query)
    nlp_r, emb_r = await asyncio.gather(nlp_coro, emb_coro)
    T2.stop(f"nlp_entities={len(nlp_r.get('entities',[]))} emb_dim={len(emb_r) if emb_r else 0}")

    serial_time = T2.stages[0]["ms"] + T2.stages[1]["ms"]
    parallel_time = T2.stages[3]["ms"]
    T2.report("Phase 1: NLP + Embedding")
    print(f"\n  >>> Serial NLP+Embed: {serial_time:.1f}ms  |  Parallel: {parallel_time:.1f}ms  |  Speedup: {serial_time/max(parallel_time,1):.1f}x")

    # ═══ 3. 关键词提取和过滤器准备 ═══
    T3 = Timer()
    T3.start("3_keyword_extraction")
    query_keywords = extract_keywords(query)
    query_keywords_set = set(query_keywords)
    query_lower = query.lower()
    entities = nlp_result.get("entities", [])
    actions = nlp_result.get("actions", [])
    T3.stop(f"kw={len(query_keywords)} ent={len(entities)} act={len(actions)}")
    T3.report("Phase 2: Filter Preparation")

    # ═══ 4. 各层 Recall - 逐个测量内部子步骤 ═══
    combined_filters = {"nlp_entities": entities, "nlp_actions": actions}

    # ── 4a: Short-term recall 内部分解 ──
    T_short = Timer()
    T_short.start("4a_short_redis_scan_keys")
    try:
        all_keys = await redis.scan_keys(pattern=f"*{ns}*", count=100)
        T_short.stop(f"keys={len(all_keys)}")
    except Exception as e:
        T_short.stop(f"error={e}")
        all_keys = []

    if all_keys:
        T_short.start("4a_short_redis_mget_blocks")
        try:
            blocks_by_key = await redis.mget_blocks(all_keys)
            T_short.stop(f"blocks={len(blocks_by_key)}")
        except Exception as e:
            T_short.stop(f"error={e}")
            blocks_by_key = {}
    else:
        T_short.start("4a_short_redis_mget_blocks")
        T_short.stop("skipped-no-keys")
        blocks_by_key = {}

    T_short.start("4a_short_scoring_and_filter")
    from memory_service.domain.entities import MemoryBlock, MemoryType
    short_memories = []
    for key, block in blocks_by_key.items():
        try:
            if not block:
                continue
            block_ns = getattr(block, "namespace", None) or ""
            if ns and block_ns and block_ns != ns:
                continue
            content_lower = block.content.lower()
            content_keywords = set(extract_keywords(block.content))
            overlap = len(query_keywords_set & content_keywords)
            substr_hits = sum(1 for kw in query_keywords_set if kw.lower() in content_lower)
            score = float(overlap) + 0.5 * substr_hits
            if score > 0:
                block.metadata["score"] = score
                short_memories.append(block)
        except Exception:
            continue
    short_memories.sort(key=lambda m: (m.metadata or {}).get("score", 0.0), reverse=True)
    T_short.stop(f"matched={len(short_memories)}")
    T_short.report("Layer: Short-term (Redis)")

    # ── 4b: Mid-term recall ──
    T_mid = Timer()
    T_mid.start("4b_mid_pg_query")
    try:
        events = await pg_log.query(
            filters={"agent_id": agent, "namespace": ns},
            limit=10, order_by="timestamp DESC",
        )
        T_mid.stop(f"events={len(events)}")
    except Exception as e:
        T_mid.stop(f"error={e}")
        events = []

    T_mid.start("4b_mid_scoring")
    mid_memories = []
    for event in events:
        try:
            content_lower = event.content.lower()
            content_tokens = set(extract_keywords(event.content))
            keyword_overlap = len(query_keywords_set & content_tokens)
            entity_score = sum(2.0 for ne in entities if ne in content_lower) if entities else 0
            score = float(keyword_overlap) + entity_score
            if score > 0 or query.lower() in content_lower:
                mid_memories.append(event)
        except Exception:
            continue
    T_mid.stop(f"matched={len(mid_memories)}")
    T_mid.report("Layer: Mid-term (PostgreSQL)")

    # ── 4c: Vector recall ──
    T_vec = Timer()
    T_vec.start("4c_vector_qdrant_search")
    try:
        vec_results = await qdrant.search(
            query_vector=query_vector,
            limit=10,
            filters={"namespace": ns, "agent_id": agent},
            score_threshold=0.45,
        )
        T_vec.stop(f"results={len(vec_results)}")
    except Exception as e:
        T_vec.stop(f"error={e}")
        vec_results = []
    T_vec.report("Layer: Vector (Qdrant)")

    # ── 4d: Relational recall ──
    T_rel = Timer()
    T_rel.start("4d_rel_pg_fact_query")
    try:
        # Entity-based queries
        entity_tasks = []
        for entity in entities[:5]:
            for field in ("subject", "object"):
                entity_tasks.append(
                    pg_fact.query(table="facts", filters={"namespace": ns, "agent_id": agent, field: entity}, limit=10)
                )
        if entity_tasks:
            rel_results = await asyncio.gather(*entity_tasks, return_exceptions=True)
            facts = []
            seen_ids = set()
            for r in rel_results:
                if isinstance(r, list):
                    for f in r:
                        fid = f.get("fact_id", "")
                        if fid and fid not in seen_ids:
                            facts.append(f)
                            seen_ids.add(fid)
            T_rel.stop(f"entity_queries={len(entity_tasks)} facts={len(facts)}")
        else:
            T_rel.stop("no-entities")
            facts = []
    except Exception as e:
        T_rel.stop(f"error={e}")
        facts = []

    # Redis content lookup for facts
    if facts:
        T_rel.start("4d_rel_redis_content_lookup")
        redis_tasks = []
        for fact in facts[:10]:
            fact_id = fact.get("fact_id", "")
            if fact_id.startswith("fact_"):
                parts = fact_id[5:].rsplit("_", 1)
                if len(parts) == 2 and parts[1].isdigit():
                    redis_tasks.append(redis.get(parts[0]))
                else:
                    redis_tasks.append(asyncio.coroutine(lambda: None)())
            else:
                redis_tasks.append(asyncio.coroutine(lambda: None)())
        if redis_tasks:
            redis_res = await asyncio.gather(*redis_tasks, return_exceptions=True)
        T_rel.stop(f"lookups={len(redis_tasks)}")
    T_rel.report("Layer: Relational (PostgreSQL facts + Redis)")

    # ── 4e: Graph recall ──
    T_graph = Timer()
    T_graph.start("4e_graph_redis_preload")
    try:
        graph_keys = await redis.scan_keys(pattern=f"*{ns}*", count=200)
        if graph_keys:
            graph_blocks = await redis.mget_blocks(graph_keys)
        else:
            graph_blocks = {}
        T_graph.stop(f"keys={len(graph_keys)} blocks={len(graph_blocks)}")
    except Exception as e:
        T_graph.stop(f"error={e}")
        graph_blocks = {}

    T_graph.start("4e_graph_neo4j_cypher")
    try:
        cypher = """
            UNWIND $entity_names AS ename
            MATCH (n {namespace: $namespace})
            WHERE n.name = ename
            OPTIONAL MATCH (n)-[r]-(m {namespace: $namespace})
            RETURN n.name as name, labels(n) as labels,
                   COLLECT(DISTINCT {target: m.name, rel_type: type(r)}) as relationships
            LIMIT $limit
        """
        neo4j_results = await neo4j.execute_cypher(
            cypher=cypher,
            params={"namespace": ns, "entity_names": entities[:5], "limit": 10},
        )
        T_graph.stop(f"results={len(neo4j_results)}")
    except Exception as e:
        T_graph.stop(f"error={e}")
        neo4j_results = []

    # Multi-hop
    if neo4j_results:
        T_graph.start("4e_graph_multi_hop")
        try:
            matched = [r["name"] for r in neo4j_results if r.get("name")]
            hop_cypher = """
                UNWIND $matched AS mname
                MATCH (center {namespace: $namespace, name: mname})-[r]-(neighbor {namespace: $namespace})
                WHERE NOT neighbor.name IN $visited
                RETURN neighbor.name as name, labels(neighbor) as labels,
                       type(r) as edge_from_center
                LIMIT $limit
            """
            hop_results = await neo4j.execute_cypher(
                cypher=hop_cypher,
                params={"namespace": ns, "matched": matched[:5], "visited": matched, "limit": 10},
            )
            T_graph.stop(f"hop_results={len(hop_results)}")
        except Exception as e:
            T_graph.stop(f"error={e}")
    T_graph.report("Layer: Graph (Redis preload + Neo4j)")

    # ═══ 5. 所有层并行测量 ═══
    print(f"\n{'═'*75}")
    print(f"  Phase 3: All 5 layers PARALLEL (真实 gather)")
    print(f"{'─'*75}")

    T_all = Timer()
    T_all.start("5_all_layers_parallel")
    try:
        all_results = await asyncio.gather(
            svc._recall_short_term(query, ns, agent, combined_filters, query_keywords_set, query_lower),
            svc._recall_mid_term(query, ns, agent, combined_filters, query_keywords_set),
            svc._recall_vector(query, ns, agent, combined_filters, query_vector=query_vector),
            svc._recall_relational(query, ns, agent, combined_filters, query_keywords),
            svc._recall_graph(query, ns, agent, combined_filters, nlp_entities=entities),
            return_exceptions=True,
        )
        layer_names = ["short", "mid", "vector", "relational", "graph"]
        for i, (name, result) in enumerate(zip(layer_names, all_results)):
            if isinstance(result, Exception):
                print(f"    {name}: ERROR - {result}")
            else:
                print(f"    {name}: {len(result)} results")
        T_all.stop()
    except Exception as e:
        T_all.stop(f"error={e}")
    T_all.report("Phase 3: Parallel All Layers")

    # ═══ 6. Merge + PostProcess ═══
    T_merge = Timer()
    T_merge.start("6_merge_results")
    try:
        from nlp import PostProcessor
        results_by_layer = {
            RecallLayer.SHORT_TERM: all_results[0] if not isinstance(all_results[0], Exception) else [],
            RecallLayer.MID_TERM: all_results[1] if not isinstance(all_results[1], Exception) else [],
            RecallLayer.LONG_TERM_VECTOR: all_results[2] if not isinstance(all_results[2], Exception) else [],
            RecallLayer.LONG_TERM_RELATIONAL: all_results[3] if not isinstance(all_results[3], Exception) else [],
            RecallLayer.LONG_TERM_GRAPH: all_results[4] if not isinstance(all_results[4], Exception) else [],
        }
        merged = svc._merge_results(results_by_layer, query, 50)
        T_merge.stop(f"total={len(merged)}")
    except Exception as e:
        T_merge.stop(f"error={e}")
        merged = []

    T_merge.start("6b_post_process")
    try:
        dict_results = [svc._block_to_postprocess_dict(b) for b in merged]
        formatted = PostProcessor.process(dict_results)
        T_merge.stop(f"formatted={len(formatted)}")
    except Exception as e:
        T_merge.stop(f"error={e}")
    T_merge.report("Phase 4: Merge + PostProcess")

    # ═══ 汇总 ═══
    print(f"\n{'═'*75}")
    print(f"  TIMING SUMMARY")
    print(f"{'─'*75}")

    init_total = sum(s["ms"] for s in T.stages)
    nlp_emb_serial = T2.stages[0]["ms"] + T2.stages[1]["ms"]
    nlp_emb_parallel = T2.stages[3]["ms"]
    filter_prep = T3.stages[0]["ms"]

    layer_totals = {
        "short_term": sum(s["ms"] for s in T_short.stages),
        "mid_term": sum(s["ms"] for s in T_mid.stages),
        "vector": sum(s["ms"] for s in T_vec.stages),
        "relational": sum(s["ms"] for s in T_rel.stages),
        "graph": sum(s["ms"] for s in T_graph.stages),
    }
    all_parallel = T_all.stages[0]["ms"]
    merge_total = sum(s["ms"] for s in T_merge.stages)

    print(f"  Init stores:           {init_total:>8.1f}ms  (一次性开销)")
    print(f"  NLP processing:        {T2.stages[0]['ms']:>8.1f}ms")
    print(f"  Embedding (cold):      {T2.stages[1]['ms']:>8.1f}ms")
    print(f"  Embedding (cached):    {T2.stages[2]['ms']:>8.1f}ms")
    print(f"  NLP+Embed parallel:    {nlp_emb_parallel:>8.1f}ms  (vs serial {nlp_emb_serial:.1f}ms)")
    print(f"  Filter prep:           {filter_prep:>8.1f}ms")
    print(f"  ─── Per-layer (serial) ───")
    for name, t in layer_totals.items():
        print(f"    {name:<22s} {t:>8.1f}ms")
    print(f"  ─── All layers parallel ───")
    print(f"    gather_all:           {all_parallel:>8.1f}ms")
    print(f"  Merge + PostProcess:   {merge_total:>8.1f}ms")
    print(f"  ─── End-to-end estimate ───")
    e2e = nlp_emb_parallel + filter_prep + all_parallel + merge_total
    print(f"    WITHOUT init:        {e2e:>8.1f}ms")
    print(f"    WITH init:           {e2e + init_total:>8.1f}ms")
    print(f"{'═'*75}")

    # Cache stats
    print(f"\n  Embedding cache: {embedding.cache_stats}")

    # Top results
    if merged:
        print(f"\n  Top results:")
        for i, m in enumerate(merged[:3]):
            print(f"    #{i+1} [{m.memory_type.value}] score={m.metadata.get('score','?'):.2f}")
            print(f"       {m.content[:100]}")

    # ── 瓶颈分析 ──
    print(f"\n{'═'*75}")
    print(f"  BOTTLENECK ANALYSIS")
    print(f"{'─'*75}")
    bottlenecks = sorted(
        [
            ("NLP processing", T2.stages[0]["ms"]),
            ("Embedding (cold)", T2.stages[1]["ms"]),
            ("Embedding (cached)", T2.stages[2]["ms"]),
            ("NLP+Embed parallel", nlp_emb_parallel),
            ("Filter prep", filter_prep),
            ("All layers parallel", all_parallel),
            ("Merge+PostProcess", merge_total),
        ],
        key=lambda x: x[1], reverse=True,
    )
    for name, ms in bottlenecks:
        bar = "█" * int(ms / max(bottlenecks[0][1], 1) * 30)
        print(f"  {name:<25s} {ms:>8.1f}ms  {bar}")
    print(f"{'═'*75}")

    # Cleanup
    for store in [redis, pg_log, qdrant, pg_fact, neo4j]:
        if hasattr(store, 'close'):
            try: await store.close()
            except: pass
    await embedding.close()

    return e2e


async def profile_http(query: str, rounds: int = 3):
    """HTTP 端到端探针"""
    import httpx
    client = httpx.AsyncClient(base_url="http://localhost:8000", timeout=120)

    T = Timer()

    T.start("http_auth")
    r = await client.post("/api/v1/auth/login", json={"username": "e2e_tester", "password": "TestPass123!"})
    token = r.json()["tokens"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    T.stop()

    times = []
    for i in range(rounds):
        label = f"recall_round{i+1}" + ("_cached" if i > 0 else "_cold")
        T.start(label)
        r = await client.post("/api/v1/memory/recall", json={
            "query": query, "namespace": "timing-v6", "agent_id": "test-agent", "limit": 5,
        }, headers=h)
        ms = T.stop(f"status={r.status_code} results={r.json().get('total',0)}")
        times.append(ms)

    T.report("HTTP End-to-End")
    if len(times) >= 2:
        print(f"\n  Cold: {times[0]:.0f}ms | Warm: {times[1]:.0f}ms | Speedup: {times[0]/max(times[1],1):.1f}x")
    await client.aclose()


async def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "一号产线PLC系统扫描周期是多少"
    mode = sys.argv[2] if len(sys.argv) > 2 else "direct"

    print("=" * 75)
    print(f"  Recall Pipeline Profiler v2")
    print(f"  Query: '{query}'")
    print(f"  Mode:  {mode}")
    print("=" * 75)

    if mode == "http":
        await profile_http(query, rounds=3)
    else:
        await profile_direct_pipeline(query)


if __name__ == "__main__":
    asyncio.run(main())
