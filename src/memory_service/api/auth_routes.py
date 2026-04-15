"""
Auth routes for memory service

This module exposes login, register, refresh, and me endpoints under
the /api/v1/auth namespace.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from memory_service.services.auth_service import AuthService
from memory_service.api.dependencies import get_auth_service
from memory_service.core.exceptions import AuthenticationError, ValidationError


router = APIRouter(prefix="/api/v1")


# ----------------------------
# Request/Response models
# ----------------------------

class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class TokenBlock(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


class UserProfile(BaseModel):
    user_id: str
    username: str
    email: Optional[str]
    roles: list[str]
    token_permission: str
    is_active: bool
    created_at: str
    updated_at: str


class LoginResponse(BaseModel):
    tokens: TokenBlock
    user: UserProfile


# Bearer token dependency for /me
security = HTTPBearer(auto_error=True)


def _to_user_profile(u) -> UserProfile:
    return UserProfile(
        user_id=u.user_id,
        username=u.username,
        email=u.email,
        roles=u.roles,
        token_permission=u.token_permission,
        is_active=u.is_active,
        created_at=u.created_at,
        updated_at=u.updated_at,
    )


@router.post("/auth/login", response_model=LoginResponse)
async def login(req: LoginRequest, auth_service: AuthService = Depends(get_auth_service)):
    """User login"""
    try:
        user = auth_service.authenticate_user(req.username, req.password)
        tokens = auth_service.create_tokens(user)
    except AuthenticationError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    tokens_out = TokenBlock(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=int(tokens["expires_in"]),
    )
    user_out = _to_user_profile(user)
    return LoginResponse(tokens=tokens_out, user=user_out)


@router.post("/auth/register", response_model=LoginResponse)
async def register(req: RegisterRequest, auth_service: AuthService = Depends(get_auth_service)):
    """Register a new user"""
    try:
        user = auth_service.register_user(req.username, req.email, req.password)
        tokens = auth_service.create_tokens(user)
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    tokens_out = TokenBlock(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=int(tokens["expires_in"]),
    )
    user_out = _to_user_profile(user)
    return LoginResponse(tokens=tokens_out, user=user_out)


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/auth/refresh", response_model=LoginResponse)
async def refresh(req: RefreshRequest, auth_service: AuthService = Depends(get_auth_service)):
    """Refresh tokens using a refresh_token"""
    try:
        tokens = auth_service.refresh_access_token(req.refresh_token)
    except AuthenticationError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    tokens_out = TokenBlock(
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
        token_type=tokens["token_type"],
        expires_in=int(tokens["expires_in"]),
    )
    user_payload = tokens.get("user")
    if isinstance(user_payload, dict) and user_payload.get("user_id"):
        user_obj = auth_service.get_user(user_payload["user_id"])
        user_out = _to_user_profile(user_obj)
    else:
        user_out = UserProfile(
            user_id=str(user_payload.get("user_id", "")) if isinstance(user_payload, dict) else "",
            username=user_payload.get("username", "") if isinstance(user_payload, dict) else "",
            email=user_payload.get("email") if isinstance(user_payload, dict) else None,
            roles=user_payload.get("roles", []) if isinstance(user_payload, dict) else [],
            token_permission=user_payload.get("token_permission", "") if isinstance(user_payload, dict) else "",
            is_active=True,
            created_at=user_payload.get("created_at", "") if isinstance(user_payload, dict) else "",
            updated_at=user_payload.get("updated_at", "") if isinstance(user_payload, dict) else "",
        )
    return LoginResponse(tokens=tokens_out, user=user_out)


@router.get("/auth/me", response_model=UserProfile)
async def me(credentials: HTTPAuthorizationCredentials = Depends(security), auth_service: AuthService = Depends(get_auth_service)):
    """Return current user profile based on access token"""
    token = credentials.credentials
    try:
        payload = auth_service.validate_access_token(token)
        user_id = payload.get("sub")
        user = auth_service.get_user(user_id)
        return _to_user_profile(user)
    except AuthenticationError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


__all__ = ["router"]
