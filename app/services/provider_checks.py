"""Non-generation, non-billable API key checks for supported providers."""

from datetime import datetime, timezone
from typing import Any

import httpx

from app.core import config

CHECK_TIMEOUT = 8.0
probe_transport: httpx.AsyncBaseTransport | None = None


def _check_request(provider: str, key: str) -> tuple[str, dict[str, str]]:
    if provider == "pollinations":
        return "https://gen.pollinations.ai/account/key", {"Authorization": f"Bearer {key}"}
    if provider == "gemini":
        return "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", {"x-goog-api-key": key}
    if provider == "openai":
        return "https://api.openai.com/v1/models", {"Authorization": f"Bearer {key}"}
    if provider == "agnes":
        return f"{config.AGNES_API_BASE_URL}/models", {"Authorization": f"Bearer {key}"}
    if provider == "kie":
        return f"{config.KIE_API_BASE_URL}/api/v1/chat/credit", {"Authorization": f"Bearer {key}"}
    if provider == "groq":
        return f"{config.GROQ_API_BASE_URL}/models", {"Authorization": f"Bearer {key}"}
    if provider == "cloudflare":
        url = f"https://api.cloudflare.com/client/v4/accounts/{config.CLOUDFLARE_ACCOUNT_ID}/tokens/verify"
        return url, {"Authorization": f"Bearer {key}"}
    raise ValueError("Unknown provider")


def _classify(status: int) -> tuple[str, str]:
    if 200 <= status < 300:
        return "healthy", "Key hoạt động; API kiểm tra không tạo nội dung."
    if status == 401:
        return "invalid_key", "Nhà cung cấp từ chối key (401)."
    if status == 403:
        return "permission_denied", "Key không có quyền cần thiết (403)."
    if status == 402:
        return "insufficient_credit", "Tài khoản hoặc hạn mức nhà cung cấp không đủ (402)."
    if status == 429:
        return "rate_limited", "API kiểm tra đang bị giới hạn tần suất (429)."
    if status >= 500:
        return "unavailable", f"Nhà cung cấp đang gặp lỗi ({status})."
    return "rejected", f"Nhà cung cấp từ chối API kiểm tra ({status})."


def invalidate_provider_check(pool, provider: str, slot: str) -> None:
    from app.services.admin import save_setting

    prefix = f"provider.health.{provider}.{slot}"
    save_setting(pool, f"{prefix}.state", "unchecked", "Key changed; run a new non-billable check.")
    save_setting(pool, f"{prefix}.message", "", "Key check message cleared after key change.")
    save_setting(pool, f"{prefix}.checked_at", "", "Key check timestamp cleared after key change.")
    save_setting(pool, f"provider.health.{provider}.state", "unchecked", "Provider key changed; run a new check.")
    save_setting(pool, f"provider.health.{provider}.checked_at", "", "Provider check timestamp cleared after key change.")


async def probe_provider_key(provider: str, key: str) -> dict[str, Any]:
    """Probe an account/model-list endpoint; never return or log the key/body."""
    url, headers = _check_request(provider, key)
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(CHECK_TIMEOUT, connect=CHECK_TIMEOUT),
            transport=probe_transport,
            follow_redirects=False,
        ) as client:
            response = await client.get(url, headers=headers)
        status = response.status_code
        if provider == "kie" and 200 <= status < 300:
            try:
                payload = response.json()
            except (ValueError, TypeError):
                payload = None
            code = payload.get("code") if isinstance(payload, dict) else None
            if str(code).isdigit() and int(code) != 200:
                status = int(code)
        if provider == "pollinations" and 200 <= status < 300:
            try:
                payload = response.json()
            except (ValueError, TypeError):
                payload = None
            if isinstance(payload, dict) and payload.get("valid") is False:
                status = 401
        state, message = _classify(status)
    except httpx.TimeoutException:
        state, message, status = "unavailable", "Hết thời gian chờ API kiểm tra.", None
    except httpx.HTTPError:
        state, message, status = "unavailable", "Không kết nối được API kiểm tra.", None
    return {"state": state, "message": message, "http_status": status, "checked_at": checked_at}
