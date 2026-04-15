# Pull common BGE cross-encoder reranker (Ollama community quant of BAAI/bge-reranker-v2-m3).
# Quantized ~438MB; use :latest or :f16 for full quality (~636MB–1.2GB).
param(
    [string]$Tag = "q4_k_m"
)

Write-Host "Pulling qllama/bge-reranker-v2-m3:$Tag ..."
ollama pull "qllama/bge-reranker-v2-m3:$Tag"
Write-Host "Done. Verify: ollama list"
