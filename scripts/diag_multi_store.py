"""
Diagnose all storage backends: check actual data state per dimension.
Tests: PG log, PG facts, Qdrant vectors, Neo4j graph, Redis cache.
"""
import sys, asyncio, json, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

NAMESPACE = "timing-v5"

async def check_all():
    print("=" * 70)
    print(f"MULTI-DIMENSIONAL STORAGE DIAGNOSTIC — namespace: {NAMESPACE}")
    print("=" * 70)

    # --- 1. PostgreSQL Log Store (Mid-Term) ---
    print("\n[1] PostgreSQL Mid-Term Log Store")
    try:
        from memory_service.stores import get_postgres_log_store
        store = get_postgres_log_store()
        if store:
            events = await store.query(
                filters={"agent_id": "test-agent"},
                limit=200,
                order_by="timestamp DESC",
            )
            # Filter by namespace in metadata
            ns_events = [e for e in events if (e.metadata or {}).get("namespace") == NAMESPACE]
            print(f"  Total events (agent test-agent): {len(events)}")
            print(f"  Events for namespace '{NAMESPACE}': {len(ns_events)}")
            if ns_events:
                sample = ns_events[0]
                print(f"  Sample event_id: {sample.event_id}")
                print(f"  Sample content: {sample.content[:80]}")
                print(f"  Sample metadata keys: {list((sample.metadata or {}).keys())}")
                print(f"  Has entities: {bool(sample.metadata.get('entities'))}")
                print(f"  Has relations: {bool(sample.metadata.get('relations'))}")
                print(f"  Has keywords: {bool(sample.metadata.get('keywords'))}")
        else:
            print("  STORE IS None — not connected!")
    except Exception as e:
        print(f"  ERROR: {e}")

    # --- 2. PostgreSQL Fact Store (Relational) ---
    print("\n[2] PostgreSQL Fact Store (SPO Triples)")
    try:
        from memory_service.stores import get_postgres_fact_store
        store = get_postgres_fact_store()
        if store:
            facts = await store.query(
                table="facts",
                filters={"namespace": NAMESPACE},
                limit=200,
            )
            print(f"  Total facts for '{NAMESPACE}': {len(facts)}")
            if facts:
                for f in facts[:3]:
                    print(f"    {f.get('subject', '')} --[{f.get('predicate', '')}]--> {f.get('object', '')}")
        else:
            print("  STORE IS None — not connected!")
    except Exception as e:
        print(f"  ERROR: {e}")

    # --- 3. Qdrant Vector Store ---
    print("\n[3] Qdrant Vector Store")
    try:
        from memory_service.stores import get_qdrant_store
        store = get_qdrant_store()
        if store:
            count = await store.count()
            print(f"  Total vectors: {count}")

            # Load embedding adapter for a test search
            cfg_path = os.path.join(os.path.dirname(__file__), '..', 'configs', 'embedding.json')
            with open(cfg_path) as f:
                cfg = json.load(f)
            from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter
            adapter = OllamaEmbeddingAdapter({
                'base_url': 'http://localhost:11434',
                'model': cfg['embedding']['model'],
            })

            vec = await adapter.embed_text('PLC数控系统')
            results = await store.search(
                query_vector=vec, limit=3,
                filters={'namespace': NAMESPACE},
                score_threshold=0.3,
            )
            print(f"  Search results for 'PLC数控系统' in '{NAMESPACE}': {len(results)}")
            for r in results:
                meta = r.get('metadata', {})
                content = meta.get('original_text', '') or meta.get('text', '') or meta.get('content', '')
                score = r.get('score', 0)
                has_ents = bool(meta.get('entities'))
                has_rels = bool(meta.get('relations'))
                print(f"    score={score:.4f} has_entities={has_ents} has_relations={has_rels}")
                print(f"    content: {content[:80]}")

            # Check metadata keys
            if results:
                print(f"  Metadata keys: {list(results[0]['metadata'].keys())}")
        else:
            print("  STORE IS None — not connected!")
    except Exception as e:
        print(f"  ERROR: {e}")

    # --- 4. Neo4j Graph Store ---
    print("\n[4] Neo4j Graph Store")
    try:
        from memory_service.stores import get_neo4j_store
        store = get_neo4j_store()
        if store:
            # Count nodes
            node_count_result = await store.execute_cypher(
                "MATCH (n {namespace: $ns}) RETURN count(n) as cnt",
                params={"ns": NAMESPACE},
            )
            node_count = node_count_result[0].get("cnt", 0) if node_count_result else 0
            print(f"  Total nodes for '{NAMESPACE}': {node_count}")

            # Count relationships
            rel_count_result = await store.execute_cypher(
                "MATCH (n {namespace: $ns})-[r]->(m) RETURN count(r) as cnt",
                params={"ns": NAMESPACE},
            )
            rel_count = rel_count_result[0].get("cnt", 0) if rel_count_result else 0
            print(f"  Total relationships for '{NAMESPACE}': {rel_count}")

            # Sample nodes
            if node_count > 0:
                nodes = await store.execute_cypher(
                    "MATCH (n {namespace: $ns}) RETURN n.name as name, labels(n) as labels LIMIT 5",
                    params={"ns": NAMESPACE},
                )
                print(f"  Sample nodes:")
                for n in nodes:
                    print(f"    {n.get('name', '?')} [{n.get('labels', [])}]")

            # Sample relationships
            if rel_count > 0:
                rels = await store.execute_cypher(
                    "MATCH (a {namespace: $ns})-[r]->(b) RETURN a.name as from, type(r) as rel, b.name as to LIMIT 5",
                    params={"ns": NAMESPACE},
                )
                print(f"  Sample relationships:")
                for r in rels:
                    print(f"    {r.get('from', '?')} --[{r.get('rel', '?')}]--> {r.get('to', '?')}")
        else:
            print("  STORE IS None — not connected!")
    except Exception as e:
        print(f"  ERROR: {e}")

    # --- 5. Redis Short-Term Store ---
    print("\n[5] Redis Short-Term Store")
    try:
        from memory_service.stores import get_redis_store
        store = get_redis_store()
        if store:
            all_keys = []
            if hasattr(store, 'scan'):
                async for key in store.scan(match=f"*{NAMESPACE}*"):
                    all_keys.append(key)
                    if len(all_keys) >= 200:
                        break
            else:
                all_keys = await store.keys(pattern=f"*{NAMESPACE}*")
            print(f"  Total keys for '{NAMESPACE}': {len(all_keys)}")
            if all_keys:
                print(f"  Sample keys: {all_keys[:5]}")
                # Read one
                block = await store.get(all_keys[0])
                if block:
                    print(f"  Sample block content: {block.content[:80]}")
                    print(f"  Sample block metadata keys: {list((block.metadata or {}).keys())}")
        else:
            print("  STORE IS None — not connected!")
    except Exception as e:
        print(f"  ERROR: {e}")

    print("\n" + "=" * 70)
    print("DIAGNOSTIC COMPLETE")
    print("=" * 70)

asyncio.run(check_all())
