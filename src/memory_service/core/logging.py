"""
日志配置模块

提供：
- 结构化日志
- 日志级别控制
- 请求追踪日志
- 审计日志
"""

import logging
import sys
import json
from datetime import datetime
from typing import Any, Dict, Optional
from pathlib import Path
from pythonjsonlogger import jsonlogger


class JsonFormatter(jsonlogger.JsonFormatter):
    """JSON 格式化器"""
    
    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]):
        super().add_fields(log_record, record, message_dict)
        
        # 添加额外字段
        log_record['timestamp'] = datetime.utcnow().isoformat()
        log_record['level'] = record.levelname
        log_record['logger'] = record.name
        
        # 添加异常信息
        if record.exc_info:
            log_record['exception'] = self.formatException(record.exc_info)
        
        return log_record


class RequestLogger:
    """
    请求日志记录器
    
    记录：
    - 请求开始
    - 请求结束
    - 请求错误
    - 性能指标
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or logging.getLogger(__name__)
    
    def log_request_start(
        self,
        request_id: str,
        method: str,
        path: str,
        **kwargs,
    ) -> None:
        """记录请求开始"""
        self.logger.info(
            "Request started",
            extra={
                "request_id": request_id,
                "method": method,
                "path": path,
                "event": "request_start",
                **kwargs,
            },
        )
    
    def log_request_end(
        self,
        request_id: str,
        status_code: int,
        duration_ms: float,
        **kwargs,
    ) -> None:
        """记录请求结束"""
        self.logger.info(
            "Request completed",
            extra={
                "request_id": request_id,
                "status_code": status_code,
                "duration_ms": duration_ms,
                "event": "request_end",
                **kwargs,
            },
        )
    
    def log_request_error(
        self,
        request_id: str,
        error: Exception,
        **kwargs,
    ) -> None:
        """记录请求错误"""
        self.logger.error(
            "Request failed",
            exc_info=True,
            extra={
                "request_id": request_id,
                "error_type": type(error).__name__,
                "error_message": str(error),
                "event": "request_error",
                **kwargs,
            },
        )


class AuditLogger:
    """
    审计日志记录器
    
    记录：
    - 登录/登出
    - 权限变更
    - 数据写入
    - 配置修改
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or logging.getLogger("audit")
    
    def log_login(
        self,
        user_id: str,
        auth_type: str,
        success: bool,
        **kwargs,
    ) -> None:
        """记录登录事件"""
        self.logger.info(
            "User login",
            extra={
                "event": "login",
                "user_id": user_id,
                "auth_type": auth_type,
                "success": success,
                **kwargs,
            },
        )
    
    def log_logout(
        self,
        user_id: str,
        **kwargs,
    ) -> None:
        """记录登出事件"""
        self.logger.info(
            "User logout",
            extra={
                "event": "logout",
                "user_id": user_id,
                **kwargs,
            },
        )
    
    def log_permission_change(
        self,
        operator_id: str,
        target_user_id: str,
        old_permission: str,
        new_permission: str,
        **kwargs,
    ) -> None:
        """记录权限变更"""
        self.logger.warning(
            "Permission changed",
            extra={
                "event": "permission_change",
                "operator_id": operator_id,
                "target_user_id": target_user_id,
                "old_permission": old_permission,
                "new_permission": new_permission,
                **kwargs,
            },
        )
    
    def log_data_write(
        self,
        user_id: str,
        memory_type: str,
        namespace: str,
        success: bool,
        **kwargs,
    ) -> None:
        """记录数据写入"""
        self.logger.info(
            "Data written",
            extra={
                "event": "data_write",
                "user_id": user_id,
                "memory_type": memory_type,
                "namespace": namespace,
                "success": success,
                **kwargs,
            },
        )
    
    def log_config_change(
        self,
        operator_id: str,
        config_key: str,
        old_value: Any,
        new_value: Any,
        **kwargs,
    ) -> None:
        """记录配置变更"""
        self.logger.warning(
            "Configuration changed",
            extra={
                "event": "config_change",
                "operator_id": operator_id,
                "config_key": config_key,
                "old_value": str(old_value)[:100],
                "new_value": str(new_value)[:100],
                **kwargs,
            },
        )


def setup_logging(
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    json_output: bool = True,
) -> None:
    """
    配置日志系统
    
    Args:
        log_level: 日志级别
        log_file: 日志文件路径
        json_output: 是否使用 JSON 格式输出
    """
    # 创建根 logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    
    # 清除已有的处理器
    root_logger.handlers = []
    
    # 格式化器
    if json_output:
        formatter = JsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(message)s'
        )
    else:
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # 文件处理器
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    
    # 设置第三方库日志级别
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    logging.getLogger("fastapi").setLevel(logging.WARNING)
    logging.getLogger("asyncpg").setLevel(logging.WARNING)
    logging.getLogger("qdrant_client").setLevel(logging.WARNING)
    logging.getLogger("neo4j").setLevel(logging.WARNING)


# 全局日志记录器实例
_request_logger = RequestLogger()
_audit_logger = AuditLogger()


def get_request_logger() -> RequestLogger:
    """获取请求日志记录器"""
    return _request_logger


def get_audit_logger() -> AuditLogger:
    """获取审计日志记录器"""
    return _audit_logger
