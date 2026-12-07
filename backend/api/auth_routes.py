"""Authentication, registration, demo access, and admin user management endpoints."""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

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


def _extract_password(payload: dict[str, Any]) -> str:
    raw_pw = payload.get("password")
    if not isinstance(raw_pw, str):
        raise HTTPException(status_code=422, detail="Пароль должен быть строкой")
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


@auth_router.get("/api/auth/me")
async def auth_me(request: Request) -> dict[str, Any]:
    """Return current authentication state without throwing 401 on anonymous boot."""
    user = getattr(request.state, "user", None)
    return {
        "authenticated": user is not None,
        "user": _user_public(user) if user else None,
        "demo_enabled": True,
        "min_password_len": MIN_PASSWORD_LEN,
    }


@auth_router.post("/api/auth/login")
async def auth_login(request: Request, payload: dict[str, Any] = Body(...)) -> JSONResponse:
    """Authenticate an existing active account and set session cookie."""
    db = request.app.state.db
    throttle = request.app.state.throttle
    raw_user = str(payload.get("username", "")).strip().lower()
    password = str(payload.get("password", ""))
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


@auth_router.post("/api/auth/register")
async def auth_register(request: Request, payload: dict[str, Any] = Body(...)) -> JSONResponse:
    """Register a new isolated user account and sign in immediately."""
    db = request.app.state.db
    raw_user = payload.get("username")
    if not isinstance(raw_user, str):
        raise HTTPException(status_code=422, detail="Укажите логин")
    try:
        username = normalize_username(raw_user)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    password = _extract_password(payload)
    raw_name = payload.get("display_name")
    if raw_name is not None and not isinstance(raw_name, str):
        raise HTTPException(status_code=422, detail="Некорректное имя профиля")
    display_name = (raw_name or "").strip() or username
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


@auth_router.post("/api/auth/demo")
async def auth_demo(request: Request) -> JSONResponse:
    """Sign into the shared read-friendly demo account with pre-seeded HoReCa presets."""
    db = request.app.state.db
    settings = request.app.state.settings
    demo_user = await db.ensure_demo_user(settings.demo_username)
    if not demo_user["is_active"]:
        raise HTTPException(status_code=403, detail="Демо-аккаунт временно отключён")
    return await _issue_session_response(request, demo_user)


@auth_router.post("/api/auth/logout")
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


@auth_router.get("/api/admin/users")
async def admin_list_users(request: Request) -> dict[str, Any]:
    """List all registered accounts and search counts (admin only)."""
    db = request.app.state.db
    return {
        "users": await db.list_users(),
        "min_password_len": MIN_PASSWORD_LEN,
    }


@auth_router.post("/api/admin/users", status_code=201)
async def admin_create_user(
    request: Request, payload: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    """Create a user account from admin panel."""
    db = request.app.state.db
    raw_user = payload.get("username")
    if not isinstance(raw_user, str):
        raise HTTPException(status_code=422, detail="Укажите логин")
    try:
        username = normalize_username(raw_user)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err

    password = _extract_password(payload)
    raw_name = payload.get("display_name")
    if raw_name is not None and not isinstance(raw_name, str):
        raise HTTPException(status_code=422, detail="Некорректное имя")
    display_name = (raw_name or "").strip() or username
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
    return {"ok": True, "user": {**_user_public(created), "is_active": True, "searches_count": 0}}


@auth_router.post("/api/admin/users/{user_id}/active")
async def admin_set_user_active(
    user_id: str, request: Request, payload: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    """Enable or disable a non-admin account."""
    db = request.app.state.db
    target = await db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    active = payload.get("is_active")
    if not isinstance(active, bool):
        raise HTTPException(status_code=422, detail="Укажите is_active: true/false")
    if not active and target["id"] == request.state.user["id"]:
        raise HTTPException(status_code=400, detail="Нельзя отключить свою учётную запись")
    if not active and target["is_admin"]:
        raise HTTPException(status_code=400, detail="Администратора нельзя отключить из интерфейса")
    await db.set_user_active(user_id, active)
    return {"ok": True}


@auth_router.post("/api/admin/users/{user_id}/reset-password")
async def admin_reset_password(
    user_id: str, request: Request, payload: dict[str, Any] = Body(...)
) -> dict[str, Any]:
    """Reset a user's password and invalidate other sessions."""
    db = request.app.state.db
    target = await db.get_user_by_id(user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    password = _extract_password(payload)
    pw_hash = await asyncio.to_thread(hash_password, password)
    current_token = request.cookies.get(SESSION_COOKIE)
    keep_hash = (
        token_hash(current_token)
        if (current_token and target["id"] == request.state.user["id"])
        else None
    )
    await db.set_user_password(user_id, pw_hash, keep_token_hash=keep_hash)
    return {"ok": True}
