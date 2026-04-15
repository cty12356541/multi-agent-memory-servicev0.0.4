# LLM Dependencies Checklist

This checklist catalogs all LLM-related usages found within the v0.0.4 memory_service codebase and identifies the specific lines to modify or remove to eliminate LLM dependencies. No code changes have been made yet.

## Files to Review

1. adapters/openai_adapter.py
- **Status**: Remove
- **Lines**: 64-116 (generate), 117-165 (generate_stream), 166-221 (generate_structured)
- **Action**: Remove OpenAI API usage; replace with an alternative or remove LLM path

2. adapters/ollama_adapter.py
- **Status**: Remove
- **Lines**: 59-104 (generate), 109-160 (generate_stream), 161-202 (generate_structured)
- **Action**: Remove Ollama API usage; replace with local rule-based or alternative

3. adapters/openai_embedding_adapter.py
- **Status**: Remove
- **Lines**: 37-47 (embed_text), 49-60 (embed_batch)
- **Action**: Remove OpenAI embedding usage; substitute with alternative embedding method

4. adapters/ollama_embedding_adapter.py
- **Status**: Remove
- **Lines**: 39-52 (embed_text), 53-58 (embed_batch)
- **Action**: Remove Ollama embedding usage; substitute with alternative

5. adapters/ollama_rerank_adapter.py
- **Status**: Remove
- **Lines**: 42-55 (_get_client), 56-70 (_embed), 71-79 (_cosine_similarity), 80-85 (_effective_mode), 86-94 (_format_cross_encoder_prompt), 96-105 (_parse_score), 106-141 (_cross_encode_score), 142-159 (_rerank_bi_encoder), 161-176 (_rerank_cross_encoder), 178-194 (rerank), 199-202 (close)
- **Action**: Remove Ollama reranker usage; replace with alternative ranking

6. services/request_interpreter_v2.py
- **Status**: Remove
- **Lines**: 36-46 (__init__ llm_adapter), 74-81 (interpret LLM path), 144-166 (_generate_llm_plan), 154-161 (llm.generate call), 167-208 (_build_prompt), 210-225 (_parse_llm_response)
- **Action**: Remove or stub LLM-driven interpretation path; switch to rule-based processing

7. core/config.py
- **Status**: Remove
- **Lines**: 23-41 (LLMConfig fields)
- **Action**: Remove LLMConfig usage or replace with non-LLM defaults

8. adapters/__init__.py
- **Status**: Remove
- **Lines**: 14-15 (import OpenAILLMAdapter, OllamaLLMAdapter)
- **Action**: Stop exporting LLM adapters; remove references

9. adapters/factory.py
- **Status**: Remove
- **Lines**: 15-16 (import OpenAI/Ollama adapters for default), 31-33 (registry)
- **Action**: Remove default LLM adapters from registry; return only non-LLM adapters

10. main.py
- **Status**: Remove
- **Lines**: 53-55 (config.llm presence check), 86-89 (LLM log), 141-149 (request_interpreter with llm adapter), 164-185 (orchestrator initialization with llm adapter)
- **Action**: Remove LLM-related config checks and adapter wiring; ensure app can run without LLM

11. __init__ (memory_service)
- **Status**: Review
- **Lines**: Not strictly LLM code, but versioning/log messages mention v0.0.3; consider updating or aligning with v0.0.4 if needed
- **Action**: Audit for LLM references in versioning; update if necessary

12. adapters/openai_adapter.py, adapters/ollama_adapter.py, adapters/openai_embedding_adapter.py, adapters/ollama_embedding_adapter.py, adapters/ollama_rerank_adapter.py
- For each, confirm there are no hidden calls to external LLM services beyond the listed functions; if present, remove

## Validation After Removal
- Run lsp_diagnostics on modified files to ensure zero errors
- Run unit tests and any integration tests to verify no regressions
- Build the project to ensure it compiles without LLM dependencies

Open questions (if any): None at this stage; this is a scoping audit.

End of checklist
