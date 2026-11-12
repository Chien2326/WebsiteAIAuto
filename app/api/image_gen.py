from typing import Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field, field_validator

from app.api.generation_common import start_generation_or_http_error
from app.core.credits import IMAGE_CREDITS_PER_IMAGE, image_cost
from app.core.dependencies import AIApiKey, CurrentUser, DbPool
from app.services.ai_image import MODEL, generate_images
from app.services.generations import GenerationAsset, GenerationOutput


router = APIRouter(prefix="/api/image", tags=["image generation"])


class ImageGenerationPayload(BaseModel):
    prompt: str = Field(min_length=1, max_length=500)
    style: Literal["Điện ảnh", "Minh họa", "Tả thực", "3D"] = "Điện ảnh"
    aspect_ratio: Literal["1:1", "16:9", "9:16"] = "1:1"
    quantity: int = Field(default=1, ge=1, le=4)

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("Vui lòng nhập nội dung mô tả hình ảnh.")
        return prompt


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def create_image(
    payload: ImageGenerationPayload,
    user: CurrentUser,
    pool: DbPool,
    api_key: AIApiKey,
) -> dict[str, object]:
    async def produce() -> GenerationOutput:
        images, errors = await generate_images(
            payload.prompt,
            payload.style,
            payload.aspect_ratio,
            payload.quantity,
            api_key,
        )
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
            refund_credits=(payload.quantity - len(images)) * IMAGE_CREDITS_PER_IMAGE,
        )

    return await start_generation_or_http_error(
        pool,
        user,
        "image",
        payload.prompt,
        {
            "provider": "pollinations",
            "model": MODEL,
            "style": payload.style,
            "aspect_ratio": payload.aspect_ratio,
            "quantity": payload.quantity,
        },
        image_cost(payload.quantity),
        produce,
    )
