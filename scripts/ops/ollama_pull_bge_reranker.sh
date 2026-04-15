#!/usr/bin/env bash
# Pull common BGE cross-encoder reranker (BAAI bge-reranker-v2-m3 via qllama quant).
set -euo pipefail
TAG="${1:-q4_k_m}"
echo "Pulling qllama/bge-reranker-v2-m3:${TAG} ..."
ollama pull "qllama/bge-reranker-v2-m3:${TAG}"
echo "Done. Verify: ollama list"
