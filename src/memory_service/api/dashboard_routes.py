"""
Dashboard API routes for the admin frontend.

Exposes:
- GET /api/v1/dashboard/overview
- GET /api/v1/dashboard/requests
- GET /api/v1/dashboard/request/{request_id}
- GET /api/v1/dashboard/memory-activity?skip=&limit=
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from memory_service.services.auth_service import AuthService
from memory_service.api.dependencies import get_auth_service
from memory_service.core.exceptions import AuthenticationError


router = APIRouter(prefix="/api/v1")
security = HTTPBearer(bearerFormat="JWT")


def get_current_admin_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    auth_service: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    token = credentials.credentials if credentials else None
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication credentials"
        )
    try:
        payload = auth_service.validate_access_token(token)
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token"
        )

    roles = payload.get("roles", []) or []
    if "admin" not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required"
        )
    return payload


# ---------------------------  Pydantic Models  ---------------------------


class ErrorItem(BaseModel):
    request_id: str
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class OverviewInner(BaseModel):
    total_requests: int
    failed_requests: int
    success_rate: float
    average_duration_ms: float
    read_layers: Dict[str, int]
    write_targets: Dict[str, int]
    recent_errors: List[ErrorItem]


class HealthEntry(BaseModel):
    status: str
    detail: str


class Metrics(BaseModel):
    total_requests: int
    total_errors: int
    request_counts: Dict[str, int]
    average_durations: Dict[str, float]
    llm_calls: Dict[str, int]


class DashboardOverviewResponse(BaseModel):
    overview: OverviewInner
    health: Dict[str, HealthEntry]
    metrics: Metrics


class RequestItem(BaseModel):
    request_id: str
    agent_name: str
    status: str
    duration_ms: int
    trace: Optional[Dict[str, Any]] = None
    execution_details: Optional[Dict[str, Any]] = None
    answer_preview: Optional[str] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class RequestsResponse(BaseModel):
    items: List[RequestItem]


class MemoryActivityItem(BaseModel):
    request_id: str
    read_layers: Dict[str, int]
    write_targets: Dict[str, int]
    degradations: List[str]


class MemoryActivityResponse(BaseModel):
    requests: int
    items: List[MemoryActivityItem]
    total: int
    skip: int
    limit: int


# ---------------------------  Endpoints  ---------------------------


@router.get(
    "/dashboard/overview",
    response_model=DashboardOverviewResponse,
    summary="Dashboard overview (admin only)",
)
def dashboard_overview(
    current: Dict[str, Any] = Depends(get_current_admin_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> DashboardOverviewResponse:
    data = auth_service.get_dashboard_overview()
    return DashboardOverviewResponse.parse_obj(data)


@router.get(
    "/dashboard/requests", response_model=RequestsResponse, summary="Dashboard requests list"
)
def dashboard_requests(
    current: Dict[str, Any] = Depends(get_current_admin_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> RequestsResponse:
    logs = auth_service.get_request_log()
    items: List[RequestItem] = []
    for r in logs:
        trace = r.get("trace")
        execution = r.get("execution_details")
        items.append(
            RequestItem(
                request_id=r.get("request_id", ""),
                agent_name=r.get("agent_name", ""),
                status=r.get("status", "")
                if "status" in r
                else ("success" if r.get("success", True) else "failed"),
                duration_ms=int(r.get("duration_ms", 0)),
                trace={
                    "degradation_info": trace.get("degradation_info")
                    if isinstance(trace, dict)
                    else None,
                    "degradation_reasons": trace.get("degradation_reasons")
                    if isinstance(trace, dict)
                    else None,
                    "timing_ms": trace.get("timing_ms") if isinstance(trace, dict) else None,
                    "error_message": trace.get("error_message")
                    if isinstance(trace, dict)
                    else None,
                }
                if trace
                else None,
                execution_details={
                    "request_text": execution.get("request_text")
                    if isinstance(execution, dict)
                    else None,
                    "request_type": execution.get("request_type")
                    if isinstance(execution, dict)
                    else None,
                    "plan_reasoning": execution.get("plan_reasoning")
                    if isinstance(execution, dict)
                    else None,
                    "read_layers": execution.get("read_layers")
                    if isinstance(execution, dict)
                    else None,
                    "write_targets": execution.get("write_targets")
                    if isinstance(execution, dict)
                    else None,
                    "write_summaries": execution.get("write_summaries")
                    if isinstance(execution, dict)
                    else None,
                    "memory_titles": execution.get("memory_titles")
                    if isinstance(execution, dict)
                    else None,
                }
                if execution
                else None,
                answer_preview=r.get("answer_preview"),
                error_type=r.get("error_type"),
                error_message=r.get("error_message"),
            )
        )
    return RequestsResponse(items=items)


@router.get(
    "/dashboard/request/{request_id}",
    response_model=RequestItem,
    summary="Dashboard request detail",
)
def dashboard_request_detail(
    request_id: str,
    current: Dict[str, Any] = Depends(get_current_admin_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> RequestItem:
    logs = auth_service.get_request_log()
    # Try to find exact match
    for r in logs:
        if r.get("request_id") == request_id:
            trace = r.get("trace")
            execd = r.get("execution_details")
            return RequestItem(
                request_id=r.get("request_id", request_id),
                agent_name=r.get("agent_name", ""),
                status=r.get("status", "")
                if "status" in r
                else ("success" if r.get("success", True) else "failed"),
                duration_ms=int(r.get("duration_ms", 0)),
                trace={
                    "degradation_info": trace.get("degradation_info")
                    if isinstance(trace, dict)
                    else None,
                    "degradation_reasons": trace.get("degradation_reasons")
                    if isinstance(trace, dict)
                    else None,
                    "timing_ms": trace.get("timing_ms") if isinstance(trace, dict) else None,
                    "error_message": trace.get("error_message")
                    if isinstance(trace, dict)
                    else None,
                }
                if trace
                else None,
                execution_details={
                    "request_text": execd.get("request_text") if isinstance(execd, dict) else None,
                    "request_type": execd.get("request_type") if isinstance(execd, dict) else None,
                    "plan_reasoning": execd.get("plan_reasoning")
                    if isinstance(execd, dict)
                    else None,
                    "read_layers": execd.get("read_layers") if isinstance(execd, dict) else None,
                    "write_targets": execd.get("write_targets")
                    if isinstance(execd, dict)
                    else None,
                    "write_summaries": execd.get("write_summaries")
                    if isinstance(execd, dict)
                    else None,
                    "memory_titles": execd.get("memory_titles")
                    if isinstance(execd, dict)
                    else None,
                }
                if execd
                else None,
                answer_preview=r.get("answer_preview"),
                error_type=r.get("error_type"),
                error_message=r.get("error_message"),
            )
    # If not found, return a mock item matching the schema
    return RequestItem(
        request_id=request_id,
        agent_name="mock-agent",
        status="unknown",
        duration_ms=0,
        trace=None,
        execution_details=None,
        answer_preview="",
        error_type=None,
        error_message=None,
    )


@router.get(
    "/dashboard/memory-activity",
    response_model=MemoryActivityResponse,
    summary="Memory activity feed",
)
def dashboard_memory_activity(
    current: Dict[str, Any] = Depends(get_current_admin_user),
    auth_service: AuthService = Depends(get_auth_service),
    skip: int = 0,
    limit: int = 10,
) -> MemoryActivityResponse:
    logs = auth_service.get_request_log()
    total = len(logs)
    sliced = logs[skip : skip + limit]

    items: List[MemoryActivityItem] = []
    for r in sliced:
        trace = r.get("trace") or {}
        degradations: List[str] = []
        if isinstance(trace, dict):
            if trace.get("degradation_info"):
                degradations.extend(list(trace.get("degradation_info")))
            if trace.get("degradation_reasons"):
                degradations.extend(list(trace.get("degradation_reasons")))
        # Fallback to any memory-related info in execution_details for degradations if needed
        if not degradations and isinstance(r.get("execution_details"), dict):
            ed = r["execution_details"]
            if ed.get("read_layers") or ed.get("write_targets"):
                degradations.append("execution_details_present")

        items.append(
            MemoryActivityItem(
                request_id=r.get("request_id", ""),
                read_layers=r.get("read_layers", {}) or {},
                write_targets=r.get("write_targets", {}) or {},
                degradations=degradations,
            )
        )

    return MemoryActivityResponse(
        requests=total,
        items=items,
        total=total,
        skip=skip,
        limit=limit,
    )
