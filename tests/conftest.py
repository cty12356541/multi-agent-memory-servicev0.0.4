import sys
from pathlib import Path

import pytest

# Ensure the project src directory is on PYTHONPATH for absolute imports
ROOT = Path(r"D:\公司项目\multi-agent-memory-servicev0.0.3")
SRC = ROOT / "src"
if SRC.exists():
    sys.path.insert(0, str(SRC))


@pytest.fixture
def mock_config():
    class _Config:
        pass

    cfg = _Config()
    cfg.secret_key = "test-secret-key"
    cfg.issuer = "test-issuer"
    cfg.jwt_expiry_seconds = 3600
    return cfg


@pytest.fixture
def memory_service_root():
    return ROOT
