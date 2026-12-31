from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator

from app.core.rate_limit import chat_limiter, client_ip, enforce
from app.services import ai_chat
from app.services.ai_errors import AIProviderError


router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1500)

    @model_validator(mode="after")
    def non_blank(self):
        if not self.content.strip():
            raise ValueError("Tin nháº¯n khÃ´ng Ä‘Æ°á»£c Ä‘á»ƒ trá»‘ng.")
        self.content = self.content.strip()
        return self


class ChatPayload(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_history(self):
        if self.messages[-1].role != "user":
            raise ValueError("Tin nháº¯n cuá»‘i pháº£i lÃ  cÃ¢u há»i cá»§a báº¡n.")
        if sum(len(item.content) for item in self.messages) > 8000:
            raise ValueError("Äoáº¡n há»™i thoáº¡i quÃ¡ dÃ i. HÃ£y báº¯t Ä‘áº§u cuá»™c trÃ² chuyá»‡n má»›i.")
        return self


@router.post("")
async def chat(payload: ChatPayload, request: Request) -> dict[str, str]:
    session_user_id = request.session.get("user_id")
    limiter_key = f"user:{session_user_id}" if isinstance(session_user_id, str) else f"ip:{client_ip(request)}"
    enforce(chat_limiter, limiter_key, "Báº¡n Ä‘Ã£ gá»­i quÃ¡ nhiá»u tin nháº¯n. HÃ£y thá»­ láº¡i sau Ã­t phÃºt.")
    messages = [item.model_dump() for item in payload.messages]
    try:
        pool = getattr(request.app.state, "db_pool", None)
        answer = await ai_chat.reply(messages, pool)
    except AIProviderError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    return {"reply": answer}
