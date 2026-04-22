import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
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
