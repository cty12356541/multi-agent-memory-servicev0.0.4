"""Unit tests for memory_service.core.exceptions module."""

import pytest

from memory_service.core.exceptions import (
    AuthenticationError,
    BackendUnavailableError,
    ConfigurationError,
    FastPathError,
    LLMError,
    MemoryServiceError,
    NotFoundError,
    PermissionDeniedError,
    PermissionError,
    RateLimitError,
    RecallError,
    StorageError,
    TimeoutError,
    TokenExpiredError,
    ValidationError,
)


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------

class TestMemoryServiceError:
    def test_message_stored(self):
        err = MemoryServiceError("something broke")
        assert err.message == "something broke"

    def test_default_code(self):
        err = MemoryServiceError("msg")
        assert err.code == "MEMORY_SERVICE_ERROR"

    def test_custom_details(self):
        err = MemoryServiceError("msg", details={"k": "v"})
        assert err.details == {"k": "v"}

    def test_to_dict(self):
        err = MemoryServiceError("msg", details={"x": 1}, code="TEST_CODE")
        d = err.to_dict()
        assert d["error"] == "TEST_CODE"
        assert d["message"] == "msg"
        assert d["details"] == {"x": 1}

    def test_is_exception(self):
        assert issubclass(MemoryServiceError, Exception)

    def test_str_is_message(self):
        err = MemoryServiceError("hello")
        assert str(err) == "hello"


# ---------------------------------------------------------------------------
# All subclasses inherit from MemoryServiceError
# ---------------------------------------------------------------------------

ALL_EXCEPTION_CLASSES = [
    ConfigurationError,
    PermissionDeniedError,
    PermissionError,
    AuthenticationError,
    TokenExpiredError,
    NotFoundError,
    ValidationError,
    StorageError,
    RecallError,
    LLMError,
    TimeoutError,
    RateLimitError,
    FastPathError,
    BackendUnavailableError,
]


class TestInheritance:
    """All custom exceptions inherit from MemoryServiceError."""

    @pytest.mark.parametrize("exc_cls", ALL_EXCEPTION_CLASSES)
    def test_inherits_from_base(self, exc_cls):
        assert issubclass(exc_cls, MemoryServiceError)

    def test_total_count(self):
        assert len(ALL_EXCEPTION_CLASSES) == 14


# ---------------------------------------------------------------------------
# Individual exception specifics
# ---------------------------------------------------------------------------

class TestConfigurationError:
    def test_code(self):
        assert ConfigurationError("msg").code == "CONFIGURATION_ERROR"


class TestPermissionDeniedError:
    def test_code(self):
        assert PermissionDeniedError("msg").code == "PERMISSION_DENIED"


class TestPermissionError:
    """PermissionError is an alias for PermissionDeniedError."""

    def test_inherits_permission_denied(self):
        assert issubclass(PermissionError, PermissionDeniedError)

    def test_code(self):
        assert PermissionError("msg").code == "PERMISSION_DENIED"


class TestAuthenticationError:
    def test_code(self):
        assert AuthenticationError("msg").code == "AUTHENTICATION_ERROR"


class TestTokenExpiredError:
    def test_default_message(self):
        err = TokenExpiredError()
        assert err.message == "Token expired"

    def test_custom_message(self):
        err = TokenExpiredError("custom expired")
        assert err.message == "custom expired"

    def test_inherits_auth_error(self):
        assert issubclass(TokenExpiredError, AuthenticationError)


class TestNotFoundError:
    def test_message_format(self):
        err = NotFoundError("User")
        assert "User not found" in err.message

    def test_code(self):
        assert NotFoundError("X").code == "NOT_FOUND"


class TestValidationError:
    def test_field_in_details(self):
        err = ValidationError("bad input", field="email")
        assert err.details["field"] == "email"

    def test_code(self):
        assert ValidationError("msg").code == "VALIDATION_ERROR"


class TestStorageError:
    def test_storage_type_in_details(self):
        err = StorageError("disk full", storage_type="redis")
        assert err.details["storage_type"] == "redis"

    def test_no_storage_type(self):
        err = StorageError("disk full")
        assert "storage_type" not in err.details


class TestRecallError:
    def test_layer_in_details(self):
        err = RecallError("failed", layer="long_term_vector")
        assert err.details["layer"] == "long_term_vector"


class TestTimeoutError:
    def test_operation_in_details(self):
        err = TimeoutError("timed out", operation="recall")
        assert err.details["operation"] == "recall"


class TestRateLimitError:
    def test_default_message(self):
        assert RateLimitError().message == "Rate limit exceeded"

    def test_code(self):
        assert RateLimitError().code == "RATE_LIMIT_EXCEEDED"


class TestFastPathError:
    def test_code(self):
        assert FastPathError("msg").code == "FAST_PATH_ERROR"


class TestBackendUnavailableError:
    def test_code(self):
        assert BackendUnavailableError("msg").code == "BACKEND_UNAVAILABLE"
