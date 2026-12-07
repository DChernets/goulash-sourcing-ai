"""Authentication, registration, demo access, and admin user management endpoints."""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.auth import (
    DUMMY_HASH,
    MIN_PASSWORD_LEN,
    SESSION_COOKIE,
    hash_password,
    is_secure_request,
    new_session_token,
    normalize_username,
    token_hash,
    validate_password,
    verify_password,
)

auth_router = APIRouter()


class AuthUserPublic(BaseModel):
    """Public profile of an authenticated user."""

    id: str
    username: str
    display_name: str
    is_admin: bool
    is_demo: bool


class AdminUserItem(AuthUserPublic):
    """User record returned in the admin directory."""

    is_active: bool
    created_at: str | None = None
    searches_count: int = 0


class AuthMeResponse(BaseModel):
    """Current authentication session status."""

    authenticated: bool
    user: AuthUserPublic | None = None
    demo_enabled: bool = True
    min_password_len: int = MIN_PASSWORD_LEN


class AuthSessionResponse(BaseModel):
    """Session login/registration acknowledgement."""

    ok: bool = True
    user: AuthUserPublic


class OkResponse(BaseModel):
    """Generic boolean confirmation payload."""

    ok: bool = True


class LoginRequest(BaseModel):
    """Credentials payload for user sign-in."""

    username: str = ""
    password: str = ""


class RegisterRequest(BaseModel):
    """Payload to register an isolated SaaS buyer account."""

    username: str
    password: str
    display_name: str | None = None


class AdminCreateUserRequest(BaseModel):
    """Payload for administrator-provisioned buyer accounts."""

    username: str
    password: str
    display_name: str | None = None


class AdminUserActiveRequest(BaseModel):
    """Toggle active status for a non-admin account."""

    is_active: bool


class AdminResetPasswordRequest(BaseModel):
    """Reset password for an existing account."""

    password: str


class AdminUsersResponse(BaseModel):
    """List of accounts and password policy metadata."""

    users: list[AdminUserItem] = Field(default_factory=list)
    min_password_len: int = MIN_PASSWORD_LEN


class AdminCreateUserResponse(BaseModel):
    """Created account payload returned to administrators."""

    ok: bool = True
    user: AdminUserItem


def _user_public(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
        "is_admin": bool(user["is_admin"]),
        "is_demo": bool(user["is_demo"]),
    }


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _validate_pw_or_422(raw_pw: str) -> str:
    try:
        return validate_password(raw_pw)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


async def _issue_session_response(
    request: Request,
    user: dict[str, Any],
    status_code: int = 200,
) -> JSONResponse:
    db = request.app.state.db
    settings = request.app.state.settings
    token = new_session_token()
    expires = datetime.now(UTC) + timedelta(days=settings.session_days)
    await db.create_session(
        token_hash_val=token_hash(token),
        user_id=user["id"],
        expires_at=expires.isoformat(),
        ip=_client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    resp = JSONResponse({"ok": True, "user": _user_public(user)}, status_code=status_code)
    resp.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=is_secure_request(request, settings.cookie_secure),
        path="/",
    )
    return resp


@auth_router.get("/api/auth/me", response_model=AuthMeResponse, tags=["Auth"])
async def auth_me(request: Request) -> AuthMeResponse:
    """Return current authentication state without throwing 401 on anonymous boot."""
    user = getattr(request.state, "user", None)
    return AuthMeResponse(
        authenticated=user is not None,
        user=AuthUserPublic(**_user_public(user)) if user else None,
        demo_enabled=True,
        min_password_len=MIN_PASSWORD_LEN,
    )


@auth_router.post("/api/auth/login", response_model=AuthSessionResponse, tags=["Auth"])
async def auth_login(request: Request, payload: LoginRequest) -> JSONResponse:
    """Authenticate an existing active account and set session cookie."""
    db = request.app.state.db
    throttle = request.app.state.throttle
    raw_user = payload.username.strip().lower()
    password = payload.password
    ip = _client_ip(request)
    keys = (f"ip:{ip}", f"user:{raw_user}")

    if throttle.is_blocked(*keys):
        raise HTTPException(
            status_code=429,
            detail="Слишком много неудачных попыток входа. Подождите 15 минут.",
        )

    user = await db.get_user_by_username(raw_user) if raw_user else None
    stored_hash = user["password_hash"] if user else DUMMY_HASH
    valid = await asyncio.to_thread(verify_password, password, stored_hash)
    if not (valid and user and user["is_active"]):
        throttle.register_failure(*keys)
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    throttle.reset(*keys)
    return await _issue_session_response(request, user)


@auth_router.post(
    "/api/auth/register",
    status_code=201,
    response_model=AuthSessionResponse,
    tags=["Auth"],
)
async def auth_register(request: Request, payload: RegisterRequest) -> JSONResponse:
    """Register a new isolated user account and sign in immediately."""
    db = request.app.state.db
    try:
        username = normalize_username(payload.username)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    password = _validate_pw_or_422(payload.password)
    display_name = (payload.display_name or "").strip() or username
    if len(display_name) > 64:
        raise HTTPException(status_code=422, detail="Имя профиля не длиннее 64 символов")

    if await db.get_user_by_username(username):
        raise HTTPException(status_code=409, detail=f"Логин «{username}» уже занят")

    pw_hash = await asyncio.to_thread(hash_password, password)
    try:
        user = await db.create_user(
            username=username,
            display_name=display_name,
            password_hash=pw_hash,
            is_admin=False,
            is_demo=False,
        )
    except sqlite3.IntegrityError as err:
        raise HTTPException(status_code=409, detail=f"Логин «{username}» уже занят") from err

    return await _issue_session_response(request, user, status_code=201)


@auth_router.post("/api/auth/demo", response_model=AuthSessionResponse, tags=["Auth"])
async def auth_demo(request: Request) -> JSONResponse:
    """Sign into the shared read-friendly demo account with pre-seeded HoReCa presets."""
    db = request.app.state.db
    settings = request.app.state.settings
    demo_user = await db.ensure_demo_user(settings.demo_username)
    if not demo_user["is_active"]:
        raise HTTPException(status_code=403, detail="Демо-аккаунт временно отключён")
    return await _issue_session_response(request, demo_user)


@auth_router.post("/api/auth/logout", response_model=OkResponse, tags=["Auth"])
async def auth_logout(request: Request) -> JSONResponse:
    """Terminate current session and clear session cookie."""
    db = request.app.state.db
    settings = request.app.state.settings
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await db.delete_session(token_hash(token))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        samesite="lax",
        secure=is_secure_request(request, settings.cookie_secure),
        path="/",
    )
    return resp


@auth_router.get("/api/admin/users", response_model=AdminUsersResponse, tags=["Admin"])
async def admin_list_users(request: Request) -> AdminUsersResponse:
    """List all registered accounts and search counts (admin only)."""
    db = request.app.state.db
    users = await db.list_users()
    return AdminUsersResponse(
        users=[AdminUserItem(**u) for u in users],
        min_password_len=MIN_PASSWORD_LEN,
    )


@auth_router.post(
    "/api/admin/users",
    status_code=201,
    response_model=AdminCreateUserResponse,
    tags=["Admin"],
)
async def admin_create_user(
    request: Request, payload: AdminCreateUserRequest
) -> AdminCreateUserResponse:
    """Create a user account from admin panel."""
    db = request.app.state.db
    try:
        username = normalize_username(payload.username)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    password = _validate_pw_or_422(payload.password)
    display_name = (payload.display_name or "").strip() or username
    if len(display_name) > 64:
        raise HTTPException(status_code=422, detail="Имя не длиннее 64 символов")

    if await db.get_user_by_username(username):
        raise HTTPException(status_code=409, detail=f"Пользователь «{username}» уже существует")

    pw_hash = await asyncio.to_thread(hash_password, password)
    try:
        created = await db.create_user(
            username=username,
            display_name=display_name,
            password_hash=pw_hash,
            is_admin=False,
            is_demo=False,
        )
    except sqlite3.IntegrityError as err:
        raise HTTPException(
            status_code=409, detail=f"Пользователь «{username}» уже существует"
        ) from err
    return AdminCreateUserResponse(
        ok=True,
        user=AdminUserItem(**_user_public(created), is_active=True, searches_count=0),
    )


@auth_router.post(
    "/api/admin/users/{user_id}/active", response_model=OkResponse, tags=["Admin"]
)
async def admin_set_user_active(
    user_id: str, request: Request, payload: AdminUserActiveRequest
) -> OkResponse:
    """Enable or disable a non-admin account."""
    db = request.app.state.db
    target = await db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if not payload.is_active and target["id"] == request.state.user["id"]:
        raise HTTPException(status_code=400, detail="Нельзя отключить свою учётную запись")
    if not payload.is_active and target["is_admin"]:
        raise HTTPException(status_code=400, detail="Администратора нельзя отключить из интерфейса")
    await db.set_user_active(user_id, payload.is_active)
    return OkResponse(ok=True)


@auth_router.post(
    "/api/admin/users/{user_id}/reset-password",
    response_model=OkResponse,
    tags=["Admin"],
)
async def admin_reset_password(
    user_id: str, request: Request, payload: AdminResetPasswordRequest
) -> OkResponse:
    """Reset a user's password and invalidate other sessions."""
    db = request.app.state.db
    target = await db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    password = _validate_pw_or_422(payload.password)
    pw_hash = await asyncio.to_thread(hash_password, password)
    current_token = request.cookies.get(SESSION_COOKIE)
    keep_hash = (
        token_hash(current_token)
        if (current_token and target["id"] == request.state.user["id"])
        else None
    )
    await db.set_user_password(user_id, pw_hash, keep_token_hash=keep_hash)
    return OkResponse(ok=True)
