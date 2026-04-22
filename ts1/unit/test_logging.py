"""Unit tests for memory_service.core.logging module."""

import json
import logging
import sys
from io import StringIO
from unittest.mock import patch

import pytest

from memory_service.core.logging import (
    AuditLogger,
    JsonFormatter,
    RequestLogger,
    get_audit_logger,
    get_request_logger,
    setup_logging,
)


# ---------------------------------------------------------------------------
# JsonFormatter
# ---------------------------------------------------------------------------

class TestJsonFormatter:
    def test_add_fields_contains_required_keys(self):
        formatter = JsonFormatter()
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="hello", args=(), exc_info=None,
        )
        log_record = {}
        formatter.add_fields(log_record, record, {})
        assert "timestamp" in log_record
        assert "level" in log_record
        assert "logger" in log_record

    def test_level_matches_record(self):
        formatter = JsonFormatter()
        record = logging.LogRecord(
            name="mod", level=logging.WARNING, pathname="", lineno=0,
            msg="warn", args=(), exc_info=None,
        )
        log_record = {}
        formatter.add_fields(log_record, record, {})
        assert log_record["level"] == "WARNING"

    def test_logger_name_preserved(self):
        formatter = JsonFormatter()
        record = logging.LogRecord(
            name="my.module", level=logging.INFO, pathname="", lineno=0,
            msg="x", args=(), exc_info=None,
        )
        log_record = {}
        formatter.add_fields(log_record, record, {})
        assert log_record["logger"] == "my.module"


# ---------------------------------------------------------------------------
# setup_logging
# ---------------------------------------------------------------------------

class TestSetupLogging:
    def test_sets_root_logger_level(self):
        setup_logging(log_level="DEBUG")
        root = logging.getLogger()
        assert root.level == logging.DEBUG

    def test_clears_existing_handlers(self):
        root = logging.getLogger()
        root.addHandler(logging.StreamHandler())
        setup_logging(log_level="INFO")
        assert len(root.handlers) == 1  # only the new console handler

    def test_console_handler_uses_stdout(self):
        setup_logging(log_level="INFO")
        root = logging.getLogger()
        assert any(
            isinstance(h, logging.StreamHandler) and h.stream is sys.stdout
            for h in root.handlers
        )

    def test_file_handler_added_when_path_provided(self, tmp_path):
        log_file = str(tmp_path / "test.log")
        setup_logging(log_level="INFO", log_file=log_file)
        root = logging.getLogger()
        file_handlers = [h for h in root.handlers if isinstance(h, logging.FileHandler)]
        assert len(file_handlers) == 1

    def test_third_party_loggers_set_to_warning(self):
        setup_logging()
        assert logging.getLogger("uvicorn").level >= logging.WARNING
        assert logging.getLogger("fastapi").level >= logging.WARNING


# ---------------------------------------------------------------------------
# RequestLogger
# ---------------------------------------------------------------------------

class TestRequestLogger:
    def test_log_request_start(self):
        buf = StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s %(request_id)s"))
        logger = logging.getLogger("test_request_start")
        logger.handlers = [handler]
        logger.setLevel(logging.INFO)

        rl = RequestLogger(logger=logger)
        rl.log_request_start(request_id="req-1", method="GET", path="/api/test")
        output = buf.getvalue()
        assert "req-1" in output

    def test_log_request_end(self):
        buf = StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s %(request_id)s"))
        logger = logging.getLogger("test_request_end")
        logger.handlers = [handler]
        logger.setLevel(logging.INFO)

        rl = RequestLogger(logger=logger)
        rl.log_request_end(request_id="req-2", status_code=200, duration_ms=42.5)
        output = buf.getvalue()
        assert "req-2" in output

    def test_log_request_error(self):
        buf = StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s %(error_type)s"))
        logger = logging.getLogger("test_request_error")
        logger.handlers = [handler]
        logger.setLevel(logging.ERROR)

        rl = RequestLogger(logger=logger)
        rl.log_request_error(request_id="req-3", error=ValueError("bad"))
        output = buf.getvalue()
        assert "ValueError" in output


# ---------------------------------------------------------------------------
# AuditLogger
# ---------------------------------------------------------------------------

class TestAuditLogger:
    def test_log_login(self):
        buf = StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s %(user_id)s"))
        logger = logging.getLogger("test_audit_login")
        logger.handlers = [handler]
        logger.setLevel(logging.INFO)

        al = AuditLogger(logger=logger)
        al.log_login(user_id="u1", auth_type="jwt", success=True)
        assert "u1" in buf.getvalue()

    def test_log_data_write(self):
        buf = StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s %(user_id)s %(memory_type)s"))
        logger = logging.getLogger("test_audit_write")
        logger.handlers = [handler]
        logger.setLevel(logging.INFO)

        al = AuditLogger(logger=logger)
        al.log_data_write(
            user_id="u1", memory_type="short_term",
            namespace="t1/ws1/a1", success=True,
        )
        output = buf.getvalue()
        assert "u1" in output
        assert "short_term" in output

    def test_log_config_change(self):
        buf = StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(message)s %(config_key)s"))
        logger = logging.getLogger("test_audit_config")
        logger.handlers = [handler]
        logger.setLevel(logging.WARNING)

        al = AuditLogger(logger=logger)
        al.log_config_change(
            operator_id="admin1", config_key="log_level",
            old_value="INFO", new_value="DEBUG",
        )
        assert "log_level" in buf.getvalue()


# ---------------------------------------------------------------------------
# Global instances
# ---------------------------------------------------------------------------

class TestGlobalInstances:
    def test_get_request_logger(self):
        rl = get_request_logger()
        assert isinstance(rl, RequestLogger)

    def test_get_audit_logger(self):
        al = get_audit_logger()
        assert isinstance(al, AuditLogger)
