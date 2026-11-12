import logging
from typing import Annotated, Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field, field_validator

from app.core.dependencies import DbPool, require_admin
from app.models.user import User
from app.services import admin


router = APIRouter(prefix="/api/admin", tags=["admin"])
logger = logging.getLogger(__name__)
CurrentAdmin = Annotated[User, Depends(require_admin)]


class UserUpdatePayload(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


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


async def _run(function, *args):
    try:
        return await anyio.to_thread.run_sync(function, *args)
    except admin.AdminError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except (PsycopgError, PoolTimeout) as error:
        logger.exception("Admin database operation failed")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Không thể truy cập cơ sở dữ liệu lúc này.",
        ) from error


@router.get("/summary")
async def dashboard(current_admin: CurrentAdmin, pool: DbPool) -> dict[str, object]:
    return await _run(admin.summary, pool)


@router.get("/users")
async def users(
    current_admin: CurrentAdmin,
    pool: DbPool,
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    items, total = await _run(admin.list_users, pool, q, limit, offset)
    return {"items": items, "total": total}


@router.patch("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_user(
    user_id: UUID,
    payload: UserUpdatePayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> None:
    await _run(admin.update_user, pool, current_admin.id, str(user_id), payload.is_active, payload.role)


@router.post("/users/{user_id}/credits")
async def adjust_credits(
    user_id: UUID,
    payload: CreditAdjustmentPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> dict[str, int]:
    balance = await _run(
        admin.adjust_credits, pool, current_admin.id, str(user_id), payload.amount, payload.reason
    )
    return {"credits_balance": balance}


@router.get("/contacts")
async def contacts(
    current_admin: CurrentAdmin,
    pool: DbPool,
    handled: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, object]:
    return {"items": await _run(admin.list_contacts, pool, handled, limit)}


@router.post("/contacts/{contact_id}/handled", status_code=status.HTTP_204_NO_CONTENT)
async def contact_handled(
    contact_id: int,
    payload: ContactHandledPayload,
    current_admin: CurrentAdmin,
    pool: DbPool,
) -> None:
    await _run(admin.set_contact_handled, pool, contact_id, payload.handled)


@router.get("/payments")
async def payments(
    current_admin: CurrentAdmin,
    pool: DbPool,
    status_filter: Literal["pending", "succeeded", "failed", "canceled", "refunded"] | None = Query(
        default=None, alias="status"
    ),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, object]:
    return {"items": await _run(admin.list_payments, pool, status_filter, limit)}
