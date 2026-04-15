from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from typing import Callable

# Import routers from the actual application for integration testing
from memory_service.api.auth_routes import router as auth_router
from memory_service.api.admin_routes import router as admin_router
from memory_service.api.dashboard_routes import router as dashboard_router


def _lifespan_for_tests() -> Callable:
    # Minimal lifespan: try to initialize AuthService, but do not start any orchestrator
    async def lifespan(app: FastAPI):
        try:
            from memory_service.services.auth_service import AuthService
            # Create a minimal AuthService instance and expose it to routes if they use app.state
            app.state.auth_service = AuthService()
        except Exception:
            # If AuthService cannot be constructed in test env, continue without it
            pass
        yield

    return lifespan


def _create_test_app() -> FastAPI:
    app = FastAPI(lifespan=_lifespan_for_tests())
    # Register only the required routers for integration tests
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    return app


@pytest.fixture(scope="session")
def client() -> TestClient:
    app = _create_test_app()
    return TestClient(app)
