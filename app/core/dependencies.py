from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from psycopg_pool import ConnectionPool

from app.core import config
from app.core.config import POLLINATIONS_API_KEY, REQUIRE_EMAIL_VERIFICATION
from app.database.connection import get_connection_pool
from app.models.user import User
from app.services.auth import get_user_by_id


async def get_session_user(request: Request) -> User | None:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, str):
        return None

    user = await get_user_by_id(user_id, get_connection_pool(request))
    # A session older than the account's session_version was revoked
    # (password change/reset, "sign out everywhere").
    if (
        user is None
        or not user.is_active
        or request.session.get("sv", 0) != user.session_version
    ):
        request.session.clear()
        return None
    return user


def start_session(request: Request, user: User) -> None:
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["sv"] = user.session_version


async def require_user(
    user: Annotated[User | None, Depends(get_session_user)],
) -> User:
    # API clients get a JSON 401; the React app handles navigation to /login.
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
        )
    return user


async def require_verified_user(
    user: Annotated[User, Depends(require_user)],
) -> User:
    if REQUIRE_EMAIL_VERIFICATION and not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Vui lòng xác thực email trước khi dùng tính năng này. "
                "Kiểm tra hộp thư của bạn hoặc gửi lại email xác thực."
            ),
        )
    return user


async def require_admin(
    user: Annotated[User, Depends(require_user)],
) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền truy cập khu vực quản trị.",
        )
    return user


def require_db_pool(request: Request) -> ConnectionPool:
    pool = get_connection_pool(request)
    if pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chưa cấu hình kết nối PostgreSQL cho ứng dụng.",
        )
    return pool


def require_ai_api_key() -> str:
    if POLLINATIONS_API_KEY is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Máy chủ chưa cấu hình POLLINATIONS_API_KEY.",
        )
    return POLLINATIONS_API_KEY


def require_provider_api_key(provider: str) -> str:
    if provider == "gemini":
        if config.GEMINI_API_KEY is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Máy chủ chưa cấu hình GEMINI_API_KEY.",
            )
        return config.GEMINI_API_KEY
    if provider == "pollinations":
        if config.POLLINATIONS_API_KEY is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Máy chủ chưa cấu hình POLLINATIONS_API_KEY.",
            )
        return config.POLLINATIONS_API_KEY
    if provider == "openai":
        if config.OPENAI_API_KEY is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Máy chủ chưa cấu hình OPENAI_API_KEY.",
            )
        return config.OPENAI_API_KEY
    if provider == "kie":
        if config.KIE_API_KEY is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Máy chủ chưa cấu hình KIE_API_KEY.",
            )
        return config.KIE_API_KEY
    if provider == "groq":
        if config.GROQ_API_KEY is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Máy chủ chưa cấu hình GROQ_API_KEY.",
            )
        return config.GROQ_API_KEY
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Nhà cung cấp AI không được hỗ trợ.",
    )


CurrentUser = Annotated[User, Depends(require_user)]
VerifiedUser = Annotated[User, Depends(require_verified_user)]
DbPool = Annotated[ConnectionPool, Depends(require_db_pool)]
AIApiKey = Annotated[str, Depends(require_ai_api_key)]
