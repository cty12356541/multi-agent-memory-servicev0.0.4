"""Admin routes for user management.

This module exposes 4 endpoints under the /api/v1 prefix:
- GET /admin/users?skip=&limit=  list users (admin only)
- PATCH /admin/users/{user_id}/roles  update user roles
- PATCH /admin/users/{user_id}/status update user active status
- POST /admin/users/{user_id}/api-keys create an API key for a user
"""

from __future__ import annotations

from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from memory_service.services.auth_service import AuthService
from memory_service.api.dependencies import get_auth_service
from memory_service.core.exceptions import AuthenticationError

_bearer = HTTPBearer(auto_error=False)


def _require_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    auth_service: AuthService = Depends(get_auth_service),
) -> Dict[str, object]:
    """Dependency: decode token and ensure admin role."""
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    token = credentials.credentials
    try:
        payload = auth_service.validate_access_token(token)
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )

    roles = payload.get("roles") if isinstance(payload, dict) else None
    if not isinstance(roles, list) or "admin" not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")

    return payload


router = APIRouter(prefix="/api/v1")


class UserItem(BaseModel):
    user_id: str
    username: str
    email: Optional[str] = None
    roles: List[str]
    token_permission: str
    is_active: bool
    created_at: str
    updated_at: str


class UsersResponse(BaseModel):
    items: List[UserItem]
    total: int
    skip: int
    limit: int


class RolesPayload(BaseModel):
    roles: List[str]


class StatusPayload(BaseModel):
    is_active: bool


class ApiKeyPayload(BaseModel):
    key_name: str
    token_permission: Optional[str] = None


@router.get("/admin/users", response_model=UsersResponse)
async def list_users(
    skip: int = 0,
    limit: int = 10,
    _admin: Dict[str, object] = Depends(_require_admin),
    auth_service: AuthService = Depends(get_auth_service),
):
    """List users with pagination. Admin only."""
    users, total = auth_service.list_users(skip=skip, limit=limit)
    items = [
        UserItem(
            user_id=u.user_id,
            username=u.username,
            email=u.email,
            roles=u.roles,
            token_permission=u.token_permission,
            is_active=u.is_active,
            created_at=u.created_at,
            updated_at=u.updated_at,
        )
        for u in users
    ]
    return UsersResponse(items=items, total=total, skip=skip, limit=limit)


@router.patch("/admin/users/{user_id}/roles")
async def update_user_roles(
    user_id: str,
    payload: RolesPayload,
    _admin: Dict[str, object] = Depends(_require_admin),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Update a user's roles. Admin only."""
    updated = auth_service.update_user_roles(user_id, payload.roles)
    return {"success": True, "user": {
        "user_id": updated.user_id,
        "username": updated.username,
        "email": updated.email,
        "roles": updated.roles,
        "token_permission": updated.token_permission,
        "is_active": updated.is_active,
        "created_at": updated.created_at,
        "updated_at": updated.updated_at,
    }}


@router.patch("/admin/users/{user_id}/status")
async def update_user_status(
    user_id: str,
    payload: StatusPayload,
    _admin: Dict[str, object] = Depends(_require_admin),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Update a user's active status. Admin only."""
    updated = auth_service.update_user_status(user_id, payload.is_active)
    return {"success": True, "user": {
        "user_id": updated.user_id,
        "username": updated.username,
        "email": updated.email,
        "roles": updated.roles,
        "token_permission": updated.token_permission,
        "is_active": updated.is_active,
        "created_at": updated.created_at,
        "updated_at": updated.updated_at,
    }}


@router.post("/admin/users/{user_id}/api-keys")
async def create_api_key(
    user_id: str,
    payload: ApiKeyPayload,
    _admin: Dict[str, object] = Depends(_require_admin),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Create an API key for a user. Admin only."""
    result = auth_service.create_api_key(user_id, payload.key_name, payload.token_permission)
    return {
        "key_id": result["key_id"],
        "api_key": result["api_key"],
        "key_prefix": result["key_prefix"],
        "token_permission": result["token_permission"],
    }


__all__ = ["router"]
