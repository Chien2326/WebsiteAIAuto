from typing import Literal

import anyio
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from app.api.generation_common import start_generation_or_http_error
from app.core.ai_models import resolve_model_option
from app.core.credits import image_cost
from app.core.dependencies import DbPool, VerifiedUser
from app.services.ai_image import generate_images
from app.services.generations import GenerationAsset, GenerationOutput
from app.services import provider_keys, model_settings


router = APIRouter(prefix="/api/image", tags=["image generation"])


class ImageGenerationPayload(BaseModel):
    prompt: str = Field(min_length=1, max_length=500)
    style: Literal["Điện ảnh", "Minh họa", "Tả thực", "3D"] = "Điện ảnh"
    aspect_ratio: Literal["1:1", "16:9", "9:16"] = "1:1"
    quantity: int = Field(default=1, ge=1, le=4)
    model: str | None = Field(default=None, max_length=150)

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("Vui lòng nhập nội dung mô tả hình ảnh.")
        return prompt


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def create_image(
    request: Request,
    payload: ImageGenerationPayload,
    user: VerifiedUser,
    pool: DbPool,
) -> dict[str, object]:
    option = resolve_model_option("image", payload.model)
    if option is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Model tạo ảnh đã chọn không hợp lệ hoặc chưa khả dụng.",
        )
    enabled = await anyio.to_thread.run_sync(model_settings.model_enabled, pool, "image", option.id)
    if not enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Model tạo ảnh này hiện đã được quản trị viên tắt.")
    api_keys = await anyio.to_thread.run_sync(provider_keys.resolve_provider_keys, pool, option.provider)
    if not api_keys:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Chưa cấu hình API key cho {option.provider}.")

    async def produce() -> GenerationOutput:
        images = []
        errors = []
        for api_key in api_keys:
            images, errors = await generate_images(
                payload.prompt, payload.style, payload.aspect_ratio, payload.quantity,
                api_key, model=option.id, provider=option.provider,
            )
            if images or not errors or not all(error.status_code in {401, 403} for error in errors):
                break
        if not images:
            raise errors[0]
        return GenerationOutput(
            assets=tuple(
                GenerationAsset(
                    f"image-{position + 1}.{image.extension}",
                    image.content_type,
                    image.content,
                )
                for position, image in enumerate(images)
            ),
                refund_credits=(payload.quantity - len(images)) * image_cost(1, option.id),
        )

    return await start_generation_or_http_error(
        pool,
        user,
        "image",
        payload.prompt,
        {
            "provider": option.provider,
            "model": option.id,
            "style": payload.style,
            "aspect_ratio": payload.aspect_ratio,
            "quantity": payload.quantity,
        },
        image_cost(payload.quantity, option.id),
        produce,
        getattr(request.state, "request_id", ""),
    )
