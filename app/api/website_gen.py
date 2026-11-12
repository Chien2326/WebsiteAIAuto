import json
import logging
from typing import Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, Field, field_validator

from app.api.generation_common import start_generation_or_http_error
from app.core.config import POLLINATIONS_TEXT_MODEL
from app.core.credits import IMAGE_CREDITS_PER_IMAGE, website_cost
from app.core.dependencies import AIApiKey, CurrentUser, DbPool
from app.services.ai_errors import AIProviderError
from app.services.ai_image import generate_image
from app.services.ai_website import generate_website
from app.services.generations import GenerationAsset, GenerationOutput
from app.services.site_builder import Theme


router = APIRouter(prefix="/api/website", tags=["website generation"])
logger = logging.getLogger(__name__)


class WebsiteGenerationPayload(BaseModel):
    prompt: str = Field(min_length=1, max_length=600)
    website_type: Literal["coffee", "portfolio", "agency", "restaurant"] = "coffee"
    palette: Literal["sage", "blue", "rose", "amber"] = "sage"
    language: Literal["Tiếng Việt", "English"] = "Tiếng Việt"
    with_hero_image: bool = True

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("Vui lòng nhập nội dung mô tả website.")
        return prompt


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def create_website(
    payload: WebsiteGenerationPayload,
    user: CurrentUser,
    pool: DbPool,
    api_key: AIApiKey,
) -> dict[str, object]:
    theme = Theme(palette=payload.palette, style=payload.website_type, language=payload.language)

    async def produce() -> GenerationOutput:
        copy = await generate_website(
            payload.prompt,
            payload.website_type,
            payload.palette,
            payload.language,
            api_key,
        )
        site = {
            "version": 2,
            "spec": copy.to_spec().model_dump(mode="json"),
            "theme": theme.model_dump(),
        }
        assets = [
            GenerationAsset(
                "website.json",
                "application/json",
                json.dumps(site, ensure_ascii=False).encode("utf-8"),
            )
        ]
        refund = 0
        if payload.with_hero_image:
            try:
                image = await generate_image(copy.hero_image_prompt, "Tả thực", "16:9", api_key)
                assets.append(
                    GenerationAsset(f"hero.{image.extension}", image.content_type, image.content)
                )
            except AIProviderError as error:
                # Keep the site; it renders with a decorative hero instead.
                logger.warning("Hero image failed, refunding its credit: %s", error.detail)
                refund = IMAGE_CREDITS_PER_IMAGE
        return GenerationOutput(assets=tuple(assets), refund_credits=refund)

    return await start_generation_or_http_error(
        pool,
        user,
        "website",
        payload.prompt,
        {
            "provider": "pollinations",
            "model": POLLINATIONS_TEXT_MODEL,
            "website_type": payload.website_type,
            "palette": payload.palette,
            "language": payload.language,
            "with_hero_image": payload.with_hero_image,
        },
        website_cost(payload.with_hero_image),
        produce,
    )
