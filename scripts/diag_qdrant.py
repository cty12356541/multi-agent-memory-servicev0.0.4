"""Diagnose Qdrant vector store state."""
import sys, asyncio, json, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

async def check():
    from memory_service.stores import get_qdrant_store
    from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter

    store = get_qdrant_store()
    count = await store.count()
    print(f'Qdrant vector count: {count}')

    health = await store.health_check()
    print(f'Qdrant health: healthy={health.healthy} details={health.details}')

    # Load embedding config
    cfg_path = os.path.join(os.path.dirname(__file__), '..', 'configs', 'embedding.json')
    with open(cfg_path) as f:
        cfg = json.load(f)

    adapter = OllamaEmbeddingAdapter({
        'base_url': 'http://localhost:11434',
        'model': cfg['embedding']['model'],
    })

    # Test 1: Search with namespace filter
    vec = await adapter.embed_text('PLC')
    results = await store.search(
        query_vector=vec, limit=5,
        filters={'namespace': 'timing-v5'},
        score_threshold=0.3,
    )
    print(f'\nSearch "PLC" in timing-v5: {len(results)} results')
    for r in results:
        content = (r['metadata'].get('original_text', '')
                   or r['metadata'].get('text', '')
                   or r['metadata'].get('content', ''))
        score = r['score']
        print(f'  score={score:.4f} len={len(content)} preview={content[:100]}')

    # Test 2: Search without namespace filter
    results2 = await store.search(query_vector=vec, limit=5, score_threshold=0.3)
    print(f'\nSearch "PLC" (all namespaces): {len(results2)} results')
    for r in results2:
        ns = r['metadata'].get('namespace', 'N/A')
        content = (r['metadata'].get('original_text', '')
                   or r['metadata'].get('text', '')
                   or r['metadata'].get('content', ''))
        score = r['score']
        print(f'  ns={ns} score={score:.4f} len={len(content)} preview={content[:100]}')

    # Test 3: Search for a specific technical term
    vec2 = await adapter.embed_text('EtherCAT总线')
    results3 = await store.search(
        query_vector=vec2, limit=3,
        filters={'namespace': 'timing-v5'},
        score_threshold=0.3,
    )
    print(f'\nSearch "EtherCAT总线" in timing-v5: {len(results3)} results')
    for r in results3:
        content = (r['metadata'].get('original_text', '')
                   or r['metadata'].get('text', '')
                   or r['metadata'].get('content', ''))
        score = r['score']
        print(f'  score={score:.4f} len={len(content)} preview={content[:100]}')

    # Test 4: Check what keys are in metadata
    if results:
        print(f'\nMetadata keys: {list(results[0]["metadata"].keys())}')

asyncio.run(check())
