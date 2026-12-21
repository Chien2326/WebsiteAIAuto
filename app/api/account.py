import json
import logging
from datetime import datetime, timezone

import anyio
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core import config
from app.core.dependencies import CurrentUser, DbPool
from app.core.rate_limit import RateLimiter, client_ip, enforce
from app.services import accounts, email_templates
from app.services.mailer import send_in_background


router = APIRouter(tags=["account"])
logger = logging.getLogger(__name__)
resend_limiter = RateLimiter(limit=3, window_seconds=60 * 60)
forgot_ip_limiter = RateLimiter(limit=5, window_seconds=15 * 60)
forgot_email_limiter = RateLimiter(limit=3, window_seconds=60 * 60)
sensitive_limiter = RateLimiter(limit=10, window_seconds=15 * 60)
ACCOUNT_LIMITERS = (resend_limiter, forgot_ip_limiter, forgot_email_limiter, sensitive_limiter)
TOO_MANY = "Bạn đã thử quá nhiều lần. Vui lòng đợi ít phút rồi thử lại."


class NewPassword(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)
    new_password_confirm: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def passwords_match(self) -> "NewPassword":
        if self.new_password != self.new_password_confirm:
            raise ValueError("Mật khẩu xác nhận không khớp.")
        return self


class TokenPayload(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class ResetPayload(NewPassword):
    token: str = Field(min_length=1, max_length=200)


class ChangePasswordPayload(NewPassword):
    current_password: str | None = Field(default=None, max_length=128)


class ForgotPayload(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class ProfilePayload(BaseModel):
    full_name: str = Field(min_length=1, max_length=100)

    @field_validator("full_name")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Họ tên không được để trống.")
        return value


class DeletePayload(BaseModel):
    confirm_email: str = Field(min_length=3, max_length=255)
    confirm_text: str = Field(min_length=1, max_length=20)
    password: str | None = Field(default=None, max_length=128)


async def _run(function, *args):
    try:
        return await anyio.to_thread.run_sync(function, *args)
    except accounts.AccountError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Account database operation failed")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Không thể xử lý yêu cầu lúc này. Vui lòng thử lại."
        ) from error


def _link(path: str, token: str) -> str:
    return f"{config.PUBLIC_BASE_URL}{path}?token={token}"


async def send_verification(pool, user_id: str) -> bool:
    """Email a fresh verification link; False if the account is already verified."""
    grant = await _run(accounts.issue_verification, pool, user_id)
    if grant is None:
        return False
    send_in_background(email_templates.verify_email(
        grant.recipient.email, grant.recipient.name, grant.token
    ))
    return True


# --- Email verification ---------------------------------------------------------


@router.post("/api/auth/verify-email")
async def verify_email(payload: TokenPayload, request: Request, pool: DbPool) -> dict[str, bool]:
    enforce(sensitive_limiter, f"ip:{client_ip(request)}", TOO_MANY)
    session_user_id = request.session.get("user_id")
    is_otp = len(payload.token) == 6 and payload.token.isdigit()
    if is_otp and not isinstance(session_user_id, str):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Vui lòng đăng nhập để xác thực email.")
    if await _run(accounts.verify_email, pool, payload.token, session_user_id if is_otp else None) is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Liên kết xác thực không hợp lệ hoặc đã hết hạn. Hãy đăng nhập và gửi lại email xác thực.",
        )
    return {"verified": True}


@router.post("/api/auth/resend-verification")
async def resend_verification(user: CurrentUser, pool: DbPool) -> dict[str, bool]:
    if user.email_verified:
        return {"sent": False}
    enforce(resend_limiter, f"user:{user.id}", "Bạn đã yêu cầu gửi lại nhiều lần. Vui lòng kiểm tra hộp thư hoặc thử lại sau.")
    return {"sent": await send_verification(pool, user.id)}


# --- Forgotten password ----------------------------------------------------------


@router.post("/api/auth/forgot-password")
async def forgot_password(payload: ForgotPayload, request: Request, pool: DbPool) -> dict[str, str]:
    generic = {
        "message": "Nếu email này đã đăng ký, bạn sẽ nhận được liên kết đặt lại mật khẩu trong vài phút."
    }
    enforce(forgot_ip_limiter, f"ip:{client_ip(request)}", TOO_MANY)
    try:
        email = validate_email(payload.email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vui lòng nhập địa chỉ email hợp lệ.") from error
    if forgot_email_limiter.hit(f"email:{email}") is not None:
        return generic  # same answer, so the limit does not reveal registered emails
    grant = await _run(accounts.issue_password_reset, pool, email)
    if grant is not None:
        send_in_background(email_templates.reset_password(
            grant.recipient.email, grant.recipient.name, _link("/reset-password", grant.token)
        ))
    return generic


@router.post("/api/auth/reset-password")
async def reset_password(payload: ResetPayload, request: Request, pool: DbPool) -> dict[str, bool]:
    enforce(sensitive_limiter, f"ip:{client_ip(request)}", TOO_MANY)
    recipient = await _run(accounts.reset_password, pool, payload.token, payload.new_password)
    if recipient is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn. Vui lòng yêu cầu liên kết mới.",
        )
    send_in_background(email_templates.password_changed(recipient.email, recipient.name))
    request.session.clear()
    return {"reset": True}


# --- Signed-in account management ----------------------------------------------------


@router.get("/api/account")
async def account(user: CurrentUser, pool: DbPool) -> dict[str, object]:
    info = await _run(accounts.account_info, pool, user.id)
    if info is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài khoản.")
    return info


@router.patch("/api/account", status_code=status.HTTP_204_NO_CONTENT)
async def update_profile(payload: ProfilePayload, user: CurrentUser, pool: DbPool) -> Response:
    await _run(accounts.update_profile, pool, user.id, payload.full_name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/account/password")
async def change_password(
    payload: ChangePasswordPayload, request: Request, user: CurrentUser, pool: DbPool
) -> dict[str, bool]:
    enforce(sensitive_limiter, f"user:{user.id}", TOO_MANY)
    recipient, version = await _run(
        accounts.change_password, pool, user.id, payload.current_password, payload.new_password
    )
    # Other devices are signed out; this one stays signed in.
    request.session["sv"] = version
    send_in_background(email_templates.password_changed(recipient.email, recipient.name))
    return {"changed": True}


@router.post("/api/account/sign-out-everywhere")
async def sign_out_everywhere(request: Request, user: CurrentUser, pool: DbPool) -> dict[str, bool]:
    request.session["sv"] = await _run(accounts.sign_out_everywhere, pool, user.id)
    return {"signed_out": True}


@router.get("/api/account/export")
async def export_data(user: CurrentUser, pool: DbPool) -> Response:
    enforce(sensitive_limiter, f"user:{user.id}", TOO_MANY)
    data = await _run(accounts.export_data, pool, user.id)
    data["exported_at"] = datetime.now(timezone.utc).isoformat()
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="c9studio-du-lieu-cua-toi.json"'},
    )


@router.post("/api/account/delete")
async def delete_account(
    payload: DeletePayload, request: Request, user: CurrentUser, pool: DbPool
) -> dict[str, bool]:
    enforce(sensitive_limiter, f"user:{user.id}", TOO_MANY)
    await _run(
        accounts.delete_account,
        pool,
        user.id,
        payload.password,
        payload.confirm_email,
        payload.confirm_text,
    )
    request.session.clear()
    return {"deleted": True}
