"""Quick test to verify Qdrant vector recall is working."""
import asyncio, sys, os, json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))


async def test():
    from memory_service.stores.long_term_vector.qdrant_store import QdrantVectorStore
    from memory_service.adapters.ollama_embedding_adapter import OllamaEmbeddingAdapter

    with open(os.path.join(os.path.dirname(__file__), '..', '..', 'configs', 'embedding.json'), encoding='utf-8') as f:
        emb_cfg = json.load(f)

    store = QdrantVectorStore(config={
        'host': os.getenv('QDRANT_HOST', 'localhost'),
        'port': int(os.getenv('QDRANT_PORT', '6333')),
        'collection_name': 'memory_vectors',
    })

    adapter = OllamaEmbeddingAdapter(config=emb_cfg)

    print('Getting embedding for test query...')
    vec = await adapter.embed_text('Fanuc数控系统')
    print(f'Vector dim: {len(vec)}')

    # Test 1: Search with namespace filter
    print('\n--- Test 1: With namespace=timing-v6 filter ---')
    results = await store.search(
        query_vector=vec,
        limit=5,
        filters={'namespace': 'timing-v6', 'agent_id': 'test-agent'},
        score_threshold=0.3,
    )
    print(f'Results: {len(results)}')
    for r in results:
        score = r['score']
        text = r['metadata'].get('original_text', '')[:80]
        print(f'  score={score:.4f} text={text}')

    # Test 2: Search without filter
    print('\n--- Test 2: Without filter ---')
    results2 = await store.search(
        query_vector=vec,
        limit=5,
        score_threshold=0.3,
    )
    print(f'Results: {len(results2)}')
    for r in results2:
        score = r['score']
        ns = r['metadata'].get('namespace', '?')
        text = r['metadata'].get('original_text', '')[:80]
        print(f'  score={score:.4f} ns={ns} text={text}')

    # Test 3: Search with very low threshold
    print('\n--- Test 3: No threshold ---')
    results3 = await store.search(
        query_vector=vec,
        limit=5,
    )
    print(f'Results: {len(results3)}')
    for r in results3:
        score = r['score']
        ns = r['metadata'].get('namespace', '?')
        text = r['metadata'].get('original_text', '')[:80]
        print(f'  score={score:.4f} ns={ns} text={text}')

    await adapter.close()
    print('\nDone.')


if __name__ == '__main__':
    asyncio.run(test())
