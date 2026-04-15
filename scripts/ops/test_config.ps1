# Configuration Loading Test Script
$ErrorActionPreference = "Stop"

Write-Host "=== Configuration Loading Test ===" -ForegroundColor Green
Write-Host ""

try {
    Write-Host "1. Testing configuration module..." -ForegroundColor Yellow
    
    $testPython = @"
import sys
sys.path.insert(0, '.')
from app.core.config import get_config

config = get_config()

# Test service config
assert config.env == "development", f"Expected env='development', got '{config.env}'"
assert config.log_level == "INFO", f"Expected log_level='INFO', got '{config.log_level}'"
assert config.default_response_mode == "agent_friendly", f"Expected default_response_mode='agent_friendly', got '{config.default_response_mode}'"

# Test auth config
assert config.auth is not None, "auth config should not be None"
assert config.auth.token_provider == "internal", f"Expected token_provider='internal', got '{config.auth.token_provider}'"

# Test LLM config
assert config.llm is not None, "llm config should not be None"
assert config.llm.provider == "openai", f"Expected provider='openai', got '{config.llm.provider}'"
assert config.llm.model == "Qwen3", f"Expected model='Qwen3', got '{config.llm.model}'"
assert config.llm.temperature == 0.1, f"Expected temperature=0.1, got {config.llm.temperature}"
assert config.llm.max_tokens == 2000, f"Expected max_tokens=2000, got {config.llm.max_tokens}"
assert config.llm.timeout == 30, f"Expected timeout=30, got {config.llm.timeout}"

# Test embedding config
assert config.embedding is not None, "embedding config should not be None"
assert config.embedding.dimension == 1536, f"Expected dimension=1536, got {config.embedding.dimension}"
assert config.embedding.batch_size == 32, f"Expected batch_size=32, got {config.embedding.batch_size}"

# Test reranker config
assert config.reranker is not None, "reranker config should not be None"
assert config.reranker.top_k == 20, f"Expected top_k=20, got {config.reranker.top_k}"

# Test policies config
assert config.policies is not None, "policies config should not be None"
assert config.policies.auto_promote_to_knowledge == True, f"Expected auto_promote_to_knowledge=True"
assert config.policies.min_importance_for_log == 0.65, f"Expected min_importance_for_log=0.65"
assert config.policies.min_confidence_for_fact_upsert == 0.80, f"Expected min_confidence_for_fact_upsert=0.80"
assert config.policies.redact_sensitive_data == True, f"Expected redact_sensitive_data=True"

# Test database configs
assert config.redis is not None, "redis config should not be None"
assert config.redis.db == 0, f"Expected redis.db=0, got {config.redis.db}"
assert config.redis.ttl_seconds == 3600, f"Expected redis.ttl_seconds=3600, got {config.redis.ttl_seconds}"

assert config.postgres is not None, "postgres config should not be None"
assert config.postgres.pool_size == 10, f"Expected postgres.pool_size=10, got {config.postgres.pool_size}"

assert config.qdrant is not None, "qdrant config should not be None"
assert config.qdrant.collection_name == "memory_vectors", f"Expected qdrant.collection_name='memory_vectors'"

assert config.neo4j is not None, "neo4j config should not be None"
assert config.neo4j.database == "neo4j", f"Expected neo4j.database='neo4j'"

print("All configuration tests passed!")
print(f"Environment: {config.env}")
print(f"LLM: {config.llm.provider}/{config.llm.model}")
print(f"Embedding: {config.embedding.provider}/{config.embedding.model}")
print(f"Databases: Redis, Postgres, Qdrant, Neo4j configured")
"@

    $result = python -c $testPython 2>&1
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host $result -ForegroundColor Cyan
        Write-Host ""
        Write-Host "SUCCESS: Configuration loading test passed!" -ForegroundColor Green
        Write-Host "All default values are correctly loaded." -ForegroundColor Green
    } else {
        Write-Host "FAILED: Configuration loading test failed!" -ForegroundColor Red
        Write-Host $result -ForegroundColor Red
        exit 1
    }

} catch {
    Write-Host "ERROR: Test failed with exception: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "=== Test Complete ===" -ForegroundColor Green
