import logging
from typing import Annotated, Literal
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from app.core.dependencies import get_session_user
from app.core.rate_limit import client_ip, contact_limiter, enforce
from app.database.connection import get_connection_pool
from app.models.user import User
from app.services.contacts import (
    ContactContextError,
    ContactPersistenceError,
    list_contact_options,
    save_contact_message,
)


router = APIRouter(prefix="/api/contact", tags=["contact"])
logger = logging.getLogger(__name__)


class ContactMessagePayload(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    subject: Literal["Lỗi tạo nội dung", "Thanh toán & credit", "Tài khoản", "Góp ý", "Khác"]
    message: str = Field(min_length=1, max_length=5000)
    generation_id: UUID | None = None
    transaction_id: UUID | None = None
    company_website: str = Field(default="", max_length=200)

    @field_validator("subject", mode="before")
    @classmethod
    def strip_subject(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("name", "message")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Trường này không được để trống.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        try:
            email = validate_email(
                value.strip(),
                check_deliverability=False,
                allow_display_name=False,
            ).normalized.lower()
        except EmailNotValidError as error:
            raise ValueError("Vui lòng nhập địa chỉ email hợp lệ.") from error
        if len(email) > 255:
            raise ValueError("Địa chỉ email không được vượt quá 255 ký tự.")
        return email


CurrentUser = Annotated[User | None, Depends(get_session_user)]


@router.get("/options")
async def contact_options(request: Request, current_user: CurrentUser) -> dict[str, list[dict[str, object]]]:
    if current_user is None:
        return {"generations": [], "transactions": []}
    pool = get_connection_pool(request)
    if pool is None:
        raise HTTPException(status_code=503, detail="Không thể tải dữ liệu liên hệ lúc này.")
    return await list_contact_options(pool, current_user.id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_contact_message(
    payload: ContactMessagePayload,
    request: Request,
    current_user: CurrentUser,
) -> dict[str, str]:
    if payload.company_website:
        return {"id": "", "message": "Tin nhắn đã được gửi."}
    limiter_key = f"user:{current_user.id}" if current_user else f"ip:{client_ip(request)}"
    enforce(
        contact_limiter,
        limiter_key,
        "Bạn đã gửi quá nhiều tin nhắn. Vui lòng thử lại sau ít phút.",
    )
    if payload.generation_id and payload.subject != "Lỗi tạo nội dung":
        raise HTTPException(status_code=422, detail="Chỉ đính kèm lượt tạo cho chủ đề lỗi tạo nội dung.")
    if payload.transaction_id and payload.subject != "Thanh toán & credit":
        raise HTTPException(status_code=422, detail="Chỉ đính kèm giao dịch cho chủ đề thanh toán & credit.")
    if payload.generation_id and payload.transaction_id:
        raise HTTPException(status_code=422, detail="Chỉ có thể đính kèm một loại tham chiếu.")

    email = current_user.email if current_user else payload.email
    if not email:
        raise HTTPException(status_code=422, detail="Vui lòng nhập địa chỉ email hợp lệ.")
    pool = get_connection_pool(request)
    if pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cần cấu hình PostgreSQL để lưu tin nhắn liên hệ.",
        )

    try:
        message_id = await save_contact_message(
            pool,
            payload.name,
            email,
            payload.subject,
            payload.message,
            current_user.id if current_user else None,
            str(payload.generation_id) if payload.generation_id else None,
            str(payload.transaction_id) if payload.transaction_id else None,
        )
    except ContactContextError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ContactPersistenceError as error:
        logger.exception("Could not save a contact message")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Không thể lưu tin nhắn lúc này. Vui lòng thử lại sau.",
        ) from error
    return {"id": message_id, "message": "Tin nhắn của bạn đã được gửi."}
