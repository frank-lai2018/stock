"""認證 API：檢查登入狀態、註冊、登入、登出與修改密碼。"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from .. import auth, config
from ..repositories import users

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str
    remember: bool = False


class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: str | None = None
    remember: bool = True


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class AdminCreateUserRequest(BaseModel):
    username: str
    password: str
    display_name: str | None = None
    role: str = "user"


class AdminResetPasswordRequest(BaseModel):
    new_password: str


class AdminSetActiveRequest(BaseModel):
    is_active: bool


class AdminSettingsRequest(BaseModel):
    allow_register: bool


@router.get("/me")
def me(user: dict | None = Depends(auth.optional_auth)):
    """回傳目前登入狀態（永遠回 200，供前端啟動時靜默初始化）。"""
    has_users = users.has_any_users()
    return {
        "authenticated": user is not None,
        "user": user,
        "has_users": has_users,
        "allow_register": (not has_users) or users.is_registration_allowed(),
    }


@router.post("/register")
def register(body: RegisterRequest, request: Request, response: Response):
    try:
        user, claimed_trades = auth.register_user(body.username, body.password, body.display_name)
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.detail) from None

    raw_token, expires_at = auth.create_session(
        user["id"],
        remember=body.remember,
        user_agent=request.headers.get("user-agent"),
        ip_addr=auth.client_ip_of(request),
    )
    auth.set_session_cookie(response, raw_token, expires_at)
    return {
        "ok": True,
        "user": {**user, "expires_at": expires_at.isoformat()},
        "claimed_trades": claimed_trades,
    }


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response):
    ip = auth.client_ip_of(request)
    try:
        user = auth.authenticate_user(body.username, body.password, client_ip=ip)
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.detail) from None

    raw_token, expires_at = auth.create_session(
        user["id"],
        remember=body.remember,
        user_agent=request.headers.get("user-agent"),
        ip_addr=ip,
    )
    auth.set_session_cookie(response, raw_token, expires_at)
    return {
        "ok": True,
        "user": {**user, "expires_at": expires_at.isoformat()},
    }


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(config.AUTH_COOKIE_NAME)
    auth.revoke_session(token)
    auth.clear_session_cookie(response)
    return {"ok": True}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: dict = Depends(auth.require_auth),
):
    token = request.cookies.get(config.AUTH_COOKIE_NAME)
    try:
        auth.change_password(user["id"], body.current_password, body.new_password, current_token=token)
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.detail) from None
    return {"ok": True, "message": "密碼已更新"}


# ---- 管理員帳號管理（僅 role=admin 可存取） ----

@router.get("/admin/users")
def admin_list_users(_admin: dict = Depends(auth.require_admin)):
    return {
        "users": auth.list_users(),
        "allow_register": users.is_registration_allowed(),
    }


@router.post("/admin/users")
def admin_create_user(body: AdminCreateUserRequest, _admin: dict = Depends(auth.require_admin)):
    if body.role not in ("user", "admin"):
        raise HTTPException(422, "角色僅支援 user 或 admin")
    try:
        user, _ = auth.register_user(
            body.username,
            body.password,
            body.display_name,
            force_admin=(body.role == "admin"),
            bypass_allow_check=True,
        )
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.detail) from None
    return {"ok": True, "user": user}


@router.post("/admin/users/{user_id}/reset-password")
def admin_reset_password(
    user_id: int,
    body: AdminResetPasswordRequest,
    _admin: dict = Depends(auth.require_admin),
):
    try:
        target = auth.admin_reset_password(user_id, body.new_password)
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.detail) from None
    return {"ok": True, "user": target, "message": f"已重設 {target['username']} 的密碼並清除舊登入工作階段"}


@router.patch("/admin/users/{user_id}/active")
def admin_set_active(
    user_id: int,
    body: AdminSetActiveRequest,
    admin: dict = Depends(auth.require_admin),
):
    try:
        target = auth.admin_set_active(user_id, body.is_active, acting_admin_id=admin["id"])
    except auth.AuthError as exc:
        raise HTTPException(exc.status_code, exc.detail) from None
    return {"ok": True, "user": target}


@router.put("/admin/settings")
def admin_update_settings(body: AdminSettingsRequest, _admin: dict = Depends(auth.require_admin)):
    enabled = auth.set_registration_allowed(body.allow_register)
    return {"ok": True, "allow_register": enabled}
