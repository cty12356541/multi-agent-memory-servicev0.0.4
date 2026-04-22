# ts1 FINDINGS

Discovered issues, anti-patterns, and observations during test infrastructure setup.

## Findings

| # | Module | Description | Severity | Status |
|---|--------|-------------|----------|--------|
| 1 | `tests/conftest.py` | Hardcoded absolute path `D:\公司项目\multi-agent-memory-servicev0.0.3` — breaks on any other machine and is version-pinned | HIGH | Logged (not fixed — outside ts1 scope) |
| 2 | `tests/conftest.py` | References v0.0.3 path even though project is v0.0.4 — stale import path | HIGH | Logged |
| 3 | `src/nlp/` | NLP module sits outside `memory_service` package — requires `PYTHONPATH=src` and careful import handling | LOW | By design — conftest.py handles via sys.path |
| 4 | Auth | In-memory auth (AuthService) persisted to JSON — no DB-backed auth in v0.0.4 | INFO | Known limitation |
| 5 | Config | `Config.get_instance()` uses `@lru_cache` — tests needing config overrides must clear the cache or set env vars before first call | MEDIUM | Workaround via env vars in conftest |
| 6 | `recall_service_v2.py` | Broken import `from src.nlp import ...` — module not resolvable via `memory_service` package path | HIGH | Logged (not fixed) |
| 7 | `write_router.py` | Imports `QdrantStore` (actual name: `QdrantVectorStore`) and `PostgresLogStore` (actual: `PostgresMidTermLogStore`) — broken imports | HIGH | Logged (not fixed) |
| 8 | `write_router.py` | Imports `Memory` from `domain.entities.memory` but class doesn't exist — only `MemoryBlock` | HIGH | Logged (not fixed) |
| 9 | `fast_recall_service.py` | `_is_factual_query` uses `r'[A-Z][a-z]+[A-Z]'` with `re.IGNORECASE`, making `[A-Z]` match lowercase — any 3+ letter word matches factual | MEDIUM | Logged (not fixed) |
| 10 | `fast_recall_service.py` | `_serialize_results` stores `hit.payload` as `MemoryBlock.metadata` — if payload contains datetime objects, `json.dumps` fails | MEDIUM | Logged (not fixed) |

## Notes

- All ts1 fixtures use `Path(__file__)` relative resolution — no hardcoded paths.
- Test ports: Redis(6380), PG(5433), Qdrant(6334), Neo4j(7688).
- HanLP model download is ~400MB on first run; cached in `~/.cache/hanlp`.
