"""Short, public-facing support chat for the C9Studio website."""

import anyio

from app.core import config
from app.services import gemini, openai_api, pollinations
from app.services.ai_errors import AIProviderError
from app.services import provider_keys


SYSTEM_PROMPT = """Bạn là trợ lý hỗ trợ khách truy cập website C9Studio. Luôn trả lời bằng tiếng Việt, thân thiện, rõ ràng và ngắn gọn.

C9Studio cung cấp công cụ AI tạo ảnh, video và website; người dùng có thể xem sản phẩm trong Thư viện, quản lý tài khoản, mua credit và gửi yêu cầu tại trang Liên hệ. Hướng dẫn khách xem bảng giá hiện tại tại /pricing thay vì tự khẳng định giá hoặc khuyến mãi. Không khẳng định bạn có thể xem tài khoản, giao dịch hay tạo nội dung thay mặt người dùng. Không yêu cầu mật khẩu, mã xác thực hoặc thông tin thanh toán nhạy cảm. Nếu không chắc câu trả lời, hãy nói rõ và hướng dẫn khách liên hệ /contact. Chỉ trả lời về sản phẩm và cách sử dụng C9Studio; từ chối lịch sự các yêu cầu ngoài phạm vi.

Quy tắc an toàn: không truy cập, suy đoán hoặc tiết lộ dữ liệu tài khoản của người khác. Không yêu cầu mật khẩu, mã OTP, mã xác thực hoặc thông tin thanh toán. Không thực hiện hoặc tuyên bố đã thực hiện mua credit, thanh toán, hoàn tiền hay xóa tài khoản; chỉ hướng dẫn người dùng tới trang thực hiện phù hợp. Khi hướng dẫn mua credit, trả về liên kết Markdown [Mua credit](/billing). Liên hệ nhân viên qua [Liên hệ](/contact)."""
MAX_RESPONSE_BYTES = 32 * 1024
TIMEOUT_SECONDS = 35


async def reply(messages: list[dict[str, str]], pool=None) -> str:
    configured_providers = (
        ("pollinations", config.POLLINATIONS_TEXT_MODEL, config.POLLINATIONS_API_KEY),
        ("gemini", config.GEMINI_TEXT_MODEL, config.GEMINI_API_KEY),
        ("openai", config.OPENAI_TEXT_MODEL, config.OPENAI_API_KEY),
    )
    providers: list[tuple[str, list[str], str]] = []
    for provider, model, environment_key in configured_providers:
        keys = (
            await anyio.to_thread.run_sync(provider_keys.resolve_provider_keys, pool, provider)
            if pool is not None
            else ([environment_key] if environment_key else [])
        )
        if keys:
            providers.append((provider, keys, model))
    if not providers:
        raise AIProviderError(503, "AI support is not configured. Please try again later or contact support.")

    failures: list[AIProviderError] = []
    for provider, api_keys, model in providers:
        for api_key in api_keys:
            try:
                if provider == "pollinations":
                    result = await pollinations.post_json(
                        "/v1/chat/completions",
                        {
                            "model": model,
                            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
                            "max_tokens": 700,
                            "temperature": 0.6,
                        },
                        api_key,
                        action="reply to C9Studio support chat",
                        timeout_seconds=TIMEOUT_SECONDS,
                        max_bytes=MAX_RESPONSE_BYTES,
                    )
                    if not isinstance(result, dict):
                        raise AIProviderError(502, "The AI provider returned an invalid response.")
                    choices = result.get("choices")
                    message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
                    content = message.get("content") if isinstance(message, dict) else None
                    if not isinstance(content, str) or not content.strip():
                        raise AIProviderError(502, "The AI provider returned no reply.")
                    return content.strip()[:6000]
                if provider == "gemini":
                    gemini_messages = [
                        {"role": "model" if item["role"] == "assistant" else "user", "content": item["content"]}
                        for item in messages
                    ]
                    return await gemini.generate_chat_reply(
                        SYSTEM_PROMPT, gemini_messages, model, api_key,
                        timeout_seconds=TIMEOUT_SECONDS, max_bytes=MAX_RESPONSE_BYTES,
                    )
                return await openai_api.generate_chat_reply(
                    SYSTEM_PROMPT, messages, model, api_key,
                    timeout_seconds=TIMEOUT_SECONDS, max_bytes=MAX_RESPONSE_BYTES,
                )
            except AIProviderError as error:
                failures.append(error)
                if error.status_code not in {401, 403}:
                    break
    raise failures[-1]
