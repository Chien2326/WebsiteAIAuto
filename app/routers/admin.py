import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Annotated, Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, Response
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field, field_validator

from app.api.payments import _record as record_gateway_result
from app.core import config
from app.core.dependencies import DbPool, require_admin
from app.models.user import User
from app.services import accounts, admin
from app.services import email_templates
from app.services.mailer import send_email
from app.services.generations import get_generation_asset_for_admin
from app.services import provider_checks, provider_keys
from app.services import payment_gateways, model_settings
from app.services import sites


router = APIRouter(prefix="/api/admin", tags=["admin"])
logger = logging.getLogger(__name__)
CurrentAdmin = Annotated[User, Depends(require_admin)]


class UserUpdatePayload(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None
    current_password: str | None = Field(default=None, max_length=128)
    reason: str | None = Field(default=None, max_length=300)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, reason: str | None) -> str | None:
        if reason is None:
            return None
        reason = reason.strip()
        if not reason:
            raise ValueError("Vui lòng nhập lý do khóa tài khoản.")
        return reason


class CreditAdjustmentPayload(BaseModel):
    amount: int = Field(ge=-admin.MAX_CREDIT_ADJUSTMENT, le=admin.MAX_CREDIT_ADJUSTMENT)
    reason: str = Field(min_length=1, max_length=300)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, reason: str) -> str:
        reason = reason.strip()
        if not reason:
            raise ValueError("Vui lòng nhập lý do điều chỉnh.")
        return reason


class ContactHandledPayload(BaseModel):
    handled: bool


class ContactReplyPayload(BaseModel):
    message: str = Field(min_length=1, max_length=10000)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Ná»™i dung pháº£n há»“i khÃ´ng Ä‘Æ°á»£c Ä‘á»ƒ trá»‘ng.")
        return value


class PlanPayload(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    price_amount: float = Field(ge=0, le=1_000_000_000)
    currency: Literal["VND", "USD"] = "VND"
    billing_interval: Literal["none", "month", "year"] = "month"
    credits_per_period: int = Field(ge=0, le=10_000_000)
    max_daily_generations: int | None = Field(default=None, ge=1, le=1_000_000)
    is_active: bool = True


class BillingPackagePayload(BaseModel):
    id: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    credits: int = Field(strict=True, gt=0, le=10_000_000)
    price_vnd: int = Field(strict=True, gt=0, le=1_000_000_000)
    bonus_percent: int = Field(default=0, ge=0, le=500)
    featured: bool = False
    is_active: bool = True


class SettingPayload(BaseModel):
    key: str = Field(min_length=2, max_length=100, pattern=r"^[a-z][a-z0-9_.-]+$")
    value: str = Field(max_length=5000)
    description: str = Field(default="", max_length=300)


class ModelTogglePayload(BaseModel):
    generation_type: Literal["image", "video", "website"]
    model_id: str = Field(min_length=1, max_length=150)
    enabled: bool


class VideoModelTogglePayload(BaseModel):
    model_id: str = Field(min_length=1, max_length=150)
    enabled: bool


class WebsiteUnpublishPayload(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Vui lòng nhập lý do gỡ xuất bản.")
        return value


class ProviderKeyPayload(BaseModel):
    api_key: str = Field(min_length=8, max_length=500)

    @field_validator("api_key")
    @classmethod
    def strip_api_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("API key cannot be empty.")
        return value


async def _run(function, *args):
    try:
        return await anyio.to_thread.run_sync(function, *args)
    except admin.AdminError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except sites.SiteError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Admin database operation failed")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Không thể truy cập cơ sở dữ liệu lúc này.",
        ) from error


@router.get("/summary")
async def dashboard(
    current_admin: CurrentAdmin,
    pool: DbPool,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
) -> dict[str, object]:
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    end = to_date or today
    start = from_date or (end - timedelta(days=29))
    if start > end or (end - start).days > 365:
        raise HTTPException(422, "Khoảng ngày không hợp lệ (tối đa 366 ngày).")
    return await _run(admin.summary, pool, start, end)


@router.get("/users")
async def users(
    current_admin: CurrentAdmin,
    pool: DbPool,
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    role: Literal["user", "admin"] | None = None,
    status: Literal["ACTIVE", "BANNED"] | None = None,
    never_login: bool = False,
    sort: Literal["created_at", "credits", "last_login"] = "created_at",
) -> dict[str, object]:
    items, total = await _run(
        admin.list_users,
        pool,
        q,
        limit,
        offset,
        role,
        status,
        never_login,
        sort,
    )
    return {"items": items, "total": total}


@router.get("/users/{user_id}/detail")
async def user_detail(
    user_id: UUID,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, object]:
    item = await _run(admin.get_user_detail, pool, str(user_id))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy người dùng này.")
    return item


@router.post("/users/{user_id}/password-reset")
async def send_password_reset(
    user_id: UUID,
    request: Request,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, bool]:
    grant = await _run(accounts.issue_password_reset_for_user, pool, str(user_id))
    if grant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài khoản đang hoạt động này.")
    link = f"{config.PUBLIC_BASE_URL}/reset-password?token={grant.token}"
    delivered = await send_email(
        email_templates.reset_password(grant.recipient.email, grant.recipient.name, link)
    )
    if not delivered:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Chưa gửi được email. Hãy kiểm tra cấu hình SMTP rồi thử lại.",
        )
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    await _run(
        admin.record_audit_log,
        pool,
        current_admin.id,
        "send_password_reset",
        str(user_id),
        {"delivery": "sent"},
        ip,
        user_agent,
    )
    return {"sent": True}


@router.patch("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_user(
    user_id: UUID,
    payload: UserUpdatePayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
    request: Request,
) -> None:
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    changes = await _run(
        admin.update_user,
        pool,
        current_admin.id,
        str(user_id),
        payload.is_active,
        payload.role,
        payload.current_password,
        payload.reason,
        ip,
        user_agent,
    )
    await _run(
        admin.record_activity,
        pool,
        current_admin.id,
        "update",
        "user",
        {
            "id": str(user_id),
            "email": changes["email"],
            "role_before": changes["role_before"],
            "role_after": changes["role_after"],
            "status_before": changes["status_before"],
            "status_after": changes["status_after"],
        },
    )


@router.post("/users/{user_id}/credits")
async def adjust_credits(
    user_id: UUID,
    payload: CreditAdjustmentPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
    request: Request,
) -> dict[str, int]:
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    balance = await _run(
        admin.adjust_credits,
        pool,
        current_admin.id,
        str(user_id),
        payload.amount,
        payload.reason,
        ip,
        user_agent,
    )
    await _run(admin.record_activity, pool, current_admin.id, "adjust_credit", "user", {"id": str(user_id), "amount": payload.amount, "reason": payload.reason})
    return {"credits_balance": balance}


@router.get("/contacts")
async def contacts(
    current_admin: CurrentAdmin,
    pool: DbPool,
    handled: bool | None = None,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    items, total = await _run(admin.list_contacts, pool, handled, q, limit, offset)
    return {"items": items, "total": total}


@router.get("/contacts/open-count")
async def open_contact_count(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, int]:
    return {"count": await _run(admin.count_open_contacts, pool)}


@router.post("/contacts/{contact_id}/handled", status_code=status.HTTP_204_NO_CONTENT)
async def contact_handled(
    contact_id: int,
    payload: ContactHandledPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> None:
    await _run(admin.set_contact_handled, pool, contact_id, payload.handled)
    await _run(admin.record_activity, pool, current_admin.id, "update", "contact", {"id": contact_id, "handled": payload.handled})


@router.post("/contacts/{contact_id}/reply")
async def reply_to_contact(
    contact_id: int,
    payload: ContactReplyPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, bool]:
    item = await _run(admin.get_contact, pool, contact_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "KhÃ´ng tÃ¬m tháº¥y tin nháº¯n liÃªn há»‡.")

    delivered = await send_email(email_templates.contact_reply(
        item["email"], item["name"], item["subject"], payload.message
    ))
    if not delivered:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "ChÆ°a gá»­i Ä‘Æ°á»£c email. HÃ£y kiá»ƒm tra cáº¥u hÃ¬nh SMTP rá»“i thá»­ láº¡i.",
        )

    await _run(admin.save_contact_reply, pool, current_admin.id, contact_id, payload.message)
    await _run(admin.record_activity, pool, current_admin.id, "reply", "contact", {"id": contact_id, "email": item["email"]})
    return {"sent": True}


@router.get("/payments")
async def payments(
    current_admin: CurrentAdmin,
    pool: DbPool,
    status_filter: Literal["pending", "succeeded", "failed", "canceled", "refunded"] | None = Query(
        default=None, alias="status"
    ),
    q: str = Query(default="", max_length=200),
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    return await _run(admin.list_payments, pool, status_filter, q, start_date, end_date, limit, offset)


@router.post("/payments/{payment_id}/check-payos")
async def check_payos_payment(
    payment_id: UUID,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, object]:
    payment = await _run(admin.get_payment_for_admin, pool, str(payment_id))
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy giao dịch này.")
    if payment["gateway"] != "payos" or payment["status"] != "pending" or not payment["order_code"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Chỉ có thể kiểm tra giao dịch payOS đang chờ.")
    try:
        result = payment_gateways.payos_status_result(
            await payment_gateways.payos_status(int(payment["order_code"]))
        )
    except payment_gateways.PaymentGatewayError as error:
        logger.warning("Admin payOS status check failed: %s", type(error).__name__)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Chưa kiểm tra được giao dịch với payOS.") from error
    outcome = None
    if result is not None:
        outcome = await record_gateway_result(pool, result)
    fresh = await _run(admin.get_payment_for_admin, pool, str(payment_id))
    return {"status": fresh["status"], "outcome": outcome.value if outcome else "pending"}


@router.get("/plans")
async def plans(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    return await _run(admin.list_plans, pool)


@router.get("/billing-packages")
async def billing_packages(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    return {"items": await _run(admin.list_billing_packages, pool)}


@router.put("/billing-packages/{package_id}")
async def save_billing_package(package_id: str, payload: BillingPackagePayload,
                               current_admin: CurrentAdmin, pool: DbPool) -> dict[str, bool]:
    if package_id != payload.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mã gói trên URL và dữ liệu không khớp.")
    snapshots = await _run(admin.save_billing_package, pool, package_id, payload.model_dump())
    await _run(admin.record_activity, pool, current_admin.id, "update", "billing_package", {
        "id": package_id, "name": payload.name, **snapshots,
    })
    return {"saved": True}


@router.post("/plans", status_code=status.HTTP_201_CREATED)
async def create_plan(payload: PlanPayload, current_admin: CurrentAdmin, pool: DbPool) -> dict[str, str]:
    plan_id = await _run(admin.save_plan, pool, None, payload.model_dump())
    await _run(admin.record_activity, pool, current_admin.id, "create", "plan", {"id": plan_id, "name": payload.name})
    return {"id": plan_id}


@router.put("/plans/{plan_id}")
async def update_plan(plan_id: UUID, payload: PlanPayload, current_admin: CurrentAdmin, pool: DbPool) -> dict[str, str]:
    saved_id = await _run(admin.save_plan, pool, str(plan_id), payload.model_dump())
    await _run(admin.record_activity, pool, current_admin.id, "update", "plan", {"id": saved_id, "name": payload.name})
    return {"id": saved_id}


@router.get("/generations")
async def generations(
    current_admin: CurrentAdmin,
    pool: DbPool,
    generation_type: Literal["image", "video", "website"] | None = Query(default=None, alias="type"),
    status_filter: Literal["queued", "processing", "completed", "failed", "unrefunded"] | None = Query(default=None, alias="status"),
    model: str | None = Query(default=None, max_length=150),
    email: str | None = Query(default=None, max_length=200),
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    error_code: str | None = Query(default=None, max_length=100),
    generation_id: UUID | None = None,
) -> dict[str, object]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ng\u00e0y b\u1eaft đ\u1ea7u ph\u1ea3i tr\u01b0\u1edbc ho\u1eb7c b\u1eb1ng ng\u00e0y k\u1ebft th\u00fac.")
    items, total = await _run(
        admin.list_generations, pool, generation_type, limit, offset, error_code,
        status_filter, model, email, start_date, end_date,
        str(generation_id) if generation_id else None,
    )
    response: dict[str, object] = {"items": items, "total": total}
    response["models"] = await _run(admin.list_generation_models, pool, generation_type)
    if generation_type == "video":
        response["provider_stats"] = await _run(model_settings.video_provider_stats, pool)
    return response


@router.get("/generations/{generation_id}/preview", response_class=Response)
async def admin_generation_website_preview(
    generation_id: UUID,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> Response:
    try:
        html = await _run(sites.generation_preview_for_admin, pool, str(generation_id))
    except (ValueError, KeyError, TypeError, OSError) as error:
        logger.exception("Could not render admin website preview")
        raise HTTPException(status.HTTP_410_GONE, "Bản xem trước website không còn khả dụng.") from error
    if html is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy bản xem trước website.")
    return Response(html, media_type="text/html", headers={
        "X-Frame-Options": "SAMEORIGIN",
        "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
        "Cache-Control": "private, no-store",
    })


@router.post("/websites/{website_id}/unpublish")
async def admin_unpublish_website(
    website_id: UUID,
    payload: WebsiteUnpublishPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, object]:
    return await _run(sites.admin_unpublish, pool, str(website_id), current_admin.id, payload.reason)


@router.get("/generations/{generation_id}/assets/{asset_id}")
async def admin_generation_asset(
    generation_id: UUID,
    asset_id: UUID,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> FileResponse:
    asset = await _run(get_generation_asset_for_admin, pool, str(generation_id), str(asset_id))
    if asset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kh\u00f4ng t\u00ecm th\u1ea5y ảnh xem tr\u01b0\u1edbc.")
    return FileResponse(asset[0], media_type=asset[1] or "application/octet-stream", headers={"Cache-Control": "private, max-age=300"})


@router.get("/generations/{generation_id}/error")
async def generation_error_detail(
    generation_id: UUID,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, object]:
    item = await _run(admin.get_generation_error_detail, pool, str(generation_id))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy chi tiết lỗi này.")
    return item


@router.get("/credits")
async def credits(current_admin: CurrentAdmin, pool: DbPool,
                  email: str = Query(default="", max_length=200),
                  type_filter: Literal["topup", "spend_image", "spend_video", "spend_website", "subscription_credit", "bonus", "refund", "generation_refund", "adjustment"] | None = Query(default=None, alias="type"),
                  start_date: date | None = None,
                  end_date: date | None = None,
                  limit: int = Query(default=20, ge=1, le=100),
                  offset: int = Query(default=0, ge=0)) -> dict[str, object]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    return await _run(admin.list_credit_ledger, pool, limit, offset, email, type_filter, start_date, end_date)


@router.get("/settings")
async def settings(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    return {"items": await _run(admin.list_settings, pool)}


@router.put("/settings")
async def save_setting(payload: SettingPayload, current_admin: CurrentAdmin, pool: DbPool) -> dict[str, bool]:
    await _run(admin.save_setting, pool, payload.key, payload.value, payload.description)
    await _run(admin.record_activity, pool, current_admin.id, "save", "setting", {"key": payload.key})
    return {"saved": True}


@router.get("/provider-keys")
async def list_provider_keys(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    items = []
    for provider, (name, _) in provider_keys.PROVIDERS.items():
        keys = await _run(provider_keys.list_provider_keys, pool, provider)
        checks = await _run(model_settings.provider_key_check_statuses, pool, provider)
        for key in keys:
            check = checks[key["slot"]]
            key["check_state"] = check["state"]
            key["check_message"] = check["message"]
            key["checked_at"] = check["checked_at"]
        items.append({"provider": provider, "name": name, "keys": keys})
    return {"items": items}


@router.put("/provider-keys/{provider}/{slot}")
async def save_provider_key(
    provider: str,
    slot: str,
    payload: ProviderKeyPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, bool]:
    if provider not in provider_keys.PROVIDERS or slot not in provider_keys.SLOTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider or key slot not found.")
    await _run(provider_keys.save_provider_key, pool, provider, slot, payload.api_key)
    await _run(provider_checks.invalidate_provider_check, pool, provider, slot)
    await _run(admin.record_activity, pool, current_admin.id, "update", "provider_api_key", {"provider": provider, "slot": slot})
    return {"saved": True}


@router.delete("/provider-keys/{provider}/{slot}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_provider_key(
    provider: str,
    slot: str,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> None:
    if provider not in provider_keys.PROVIDERS or slot not in provider_keys.SLOTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider or key slot not found.")
    await _run(provider_keys.delete_provider_key, pool, provider, slot)
    await _run(provider_checks.invalidate_provider_check, pool, provider, slot)
    await _run(admin.record_activity, pool, current_admin.id, "delete", "provider_api_key", {"provider": provider, "slot": slot})


@router.get("/activity")
async def activity(current_admin: CurrentAdmin, pool: DbPool,
                   limit: int = Query(default=20, ge=1, le=100),
                   offset: int = Query(default=0, ge=0),
                   admin_email: str = Query(default="", max_length=200),
                   entity: str = Query(default="", max_length=80),
                   start_date: date | None = None,
                   end_date: date | None = None) -> dict[str, object]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    items, total = await _run(admin.list_activity, pool, limit, offset, admin_email, entity,
                              start_date.isoformat() if start_date else "",
                              end_date.isoformat() if end_date else "")
    return {"items": items, "total": total}


@router.get("/models")
async def models(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    from app.core.ai_models import MODELS_BY_TYPE, PROVIDER_LABELS
    from app.core.credits import image_cost, video_cost, website_cost
    provider_states = await _run(model_settings.provider_statuses, pool)
    model_states = await _run(model_settings.all_model_states, pool)
    usage = await _run(model_settings.model_usage_7d, pool)
    model_rows = []
    for generation_type, options in MODELS_BY_TYPE.items():
        for option in options:
            if generation_type == "image":
                cost = f"{image_cost(1, option.id)} credit/ảnh"
            elif generation_type == "video":
                cost = f"{video_cost(5)} credit/lượt"
            else:
                cost = f"{website_cost(False)} credit/lượt (+{website_cost(True) - website_cost(False)} nếu tạo ảnh đầu trang)"
            stats = usage.get(f"{generation_type}:{option.id}", {})
            model_rows.append({
                "id": option.id, "name": option.name, "provider": option.provider,
                "type": generation_type, "tier": option.tier, "level": option.level or option.tier,
                "resolution": option.resolution or "—", "locked": option.locked,
                "enabled": model_states.get(generation_type, {}).get(option.id, True),
                "price": cost, "completed_7d": stats.get("completed", 0),
                "total_7d": stats.get("total", 0), "latest_error_at": stats.get("latest_error_at"),
                "latest_error": stats.get("latest_error"),
            })
    return {
        "providers": [{"id": key, "name": label, **provider_states[key]}
                      for key, label in PROVIDER_LABELS.items()],
        "models": model_rows,
    }


@router.put("/models/enabled")
async def toggle_model(
    payload: ModelTogglePayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, bool]:
    from app.core.ai_models import MODELS_BY_TYPE
    if payload.model_id not in {option.id for option in MODELS_BY_TYPE[payload.generation_type]}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy model này.")
    states = await _run(model_settings.all_model_states, pool)
    before = states.get(payload.generation_type, {}).get(payload.model_id, True)
    option = next(option for option in MODELS_BY_TYPE[payload.generation_type] if option.id == payload.model_id)
    await _run(model_settings.set_model_enabled, pool, payload.generation_type, payload.model_id, payload.enabled)
    await _run(admin.record_activity, pool, current_admin.id, "update", "ai_model", {
        "type": payload.generation_type, "model_id": payload.model_id, "model_name": option.name,
        "enabled_before": before, "enabled_after": payload.enabled,
    })
    return {"saved": True, "enabled": payload.enabled}


@router.put("/models/video/enabled")
async def toggle_video_model(
    payload: VideoModelTogglePayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, bool]:
    return await toggle_model(ModelTogglePayload(generation_type="video", **payload.model_dump()), current_admin, pool)


@router.post("/providers/{provider}/check")
async def check_provider(
    provider: str,
    current_admin: CurrentAdmin,
    pool: DbPool,
    slot: Literal["primary", "backup1", "backup2"] | None = Query(default=None),
) -> dict[str, object]:
    if provider not in provider_keys.PROVIDERS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown provider.")
    slots = (slot,) if slot else provider_keys.SLOTS
    results = []
    for key_slot in slots:
        secret = await _run(provider_keys.resolve_provider_key, pool, provider, key_slot)
        if secret is None:
            result = {
                "state": "missing",
                "message": "Ô chưa có key được cấu hình.",
                "http_status": None,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        else:
            result = await provider_checks.probe_provider_key(provider, secret)
        results.append({"slot": key_slot, **result})
        prefix = f"provider.health.{provider}.{key_slot}"
        await _run(admin.save_setting, pool, f"{prefix}.state", str(result["state"]), "Key check status; no secret stored.")
        await _run(admin.save_setting, pool, f"{prefix}.message", str(result["message"]), "Key check result; no secret stored.")
        await _run(admin.save_setting, pool, f"{prefix}.checked_at", str(result["checked_at"]), "Key check timestamp.")

    configured_keys = await _run(provider_keys.list_provider_keys, pool, provider)
    previous_checks = await _run(model_settings.provider_key_check_statuses, pool, provider)
    states = [previous_checks[key["slot"]]["state"] for key in configured_keys if key["configured"] and previous_checks[key["slot"]]["state"]]
    aggregate = "missing" if not any(key["configured"] for key in configured_keys) else "healthy" if "healthy" in states else "error" if states else "unchecked"
    aggregate_at = datetime.now(timezone.utc).isoformat()
    await _run(admin.save_setting, pool, f"provider.health.{provider}.state", aggregate, "Provider API key check state; no secret stored.")
    await _run(admin.save_setting, pool, f"provider.health.{provider}.checked_at", aggregate_at, "Provider key check timestamp.")
    await _run(admin.record_activity, pool, current_admin.id, "check", "provider_api_key", {
        "provider": provider, "slot": slot, "state": aggregate,
    })
    return {
        "state": results[0]["state"] if slot else aggregate,
        "checked_at": results[0]["checked_at"] if slot else aggregate_at,
        "checks": results,
        "message": results[0]["message"] if slot else None,
    }
