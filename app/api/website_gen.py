import json
import logging
from typing import Literal

import anyio
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from app.api.generation_common import start_generation_or_http_error
from app.core.ai_models import resolve_model_option
from app.core.config import POLLINATIONS_IMAGE_MODEL
from app.core.credits import IMAGE_CREDITS_PER_IMAGE, website_cost
from app.core.dependencies import DbPool, VerifiedUser
from app.services.ai_errors import AIProviderError
from app.services.ai_image import generate_image
from app.services.ai_website import generate_website
from app.services.generations import GenerationAsset, GenerationOutput
from app.services.site_builder import Theme, default_design_for_style
from app.services import provider_keys, model_settings


router = APIRouter(prefix="/api/website", tags=["website generation"])
logger = logging.getLogger(__name__)


class WebsiteGenerationPayload(BaseModel):
    prompt: str = Field(min_length=1, max_length=600)
    website_type: Literal["general", "culture", "coffee", "portfolio", "agency", "restaurant"] = "general"
    palette: Literal["auto", "sage", "blue", "rose", "amber", "terracotta", "night"] = "auto"
    language: Literal["Tiếng Việt", "English"] = "Tiếng Việt"
    with_hero_image: bool = True
    model: str | None = Field(default=None, max_length=150)

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("Vui lòng nhập nội dung mô tả website.")
        return prompt


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def create_website(
    request: Request,
    payload: WebsiteGenerationPayload,
    user: VerifiedUser,
    pool: DbPool,
) -> dict[str, object]:
    option = resolve_model_option("website", payload.model)
    if option is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Model tạo website đã chọn không hợp lệ hoặc chưa khả dụng.",
        )
    enabled = await anyio.to_thread.run_sync(model_settings.model_enabled, pool, "website", option.id)
    if not enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Model tạo website này hiện đã được quản trị viên tắt.")
    api_keys = await anyio.to_thread.run_sync(provider_keys.resolve_provider_keys, pool, option.provider)
    if not api_keys:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Dịch vụ tạo website tạm gián đoạn. Vui lòng thử lại sau.")
    hero_provider = "kie" if option.provider == "kie" else "pollinations"
    hero_model = "qwen3/text-to-image" if hero_provider == "kie" else POLLINATIONS_IMAGE_MODEL
    hero_api_keys = api_keys if hero_provider == option.provider else await anyio.to_thread.run_sync(
        provider_keys.resolve_provider_keys, pool, hero_provider
    )

    prompt_context = f"{payload.prompt} {payload.website_type}".casefold()
    selected_type = payload.website_type
    if selected_type == "general" and any(
        word in prompt_context
        for word in ("văn hóa", "văn hoá", "dân tộc", "di sản", "lịch sử", "truyền thống", "culture", "heritage", "tradition")
    ):
        selected_type = "culture"

    selected_palette = payload.palette
    if selected_palette == "auto":
        if selected_type == "culture" or any(word in prompt_context for word in ("culture", "văn hóa", "văn hoá", "di sản", "dân tộc", "heritage", "tradition")):
            selected_palette = "terracotta"
        elif any(word in prompt_context for word in ("dark", "đêm", "night", "luxury", "cao cấp", "cinema")):
            selected_palette = "night"
        elif selected_type == "coffee" or any(word in prompt_context for word in ("coffee", "cà phê", "thiên nhiên", "organic", "xanh lá")):
            selected_palette = "sage"
        elif selected_type == "restaurant" or any(word in prompt_context for word in ("food", "ẩm thực", "nhà hàng", "món ăn")):
            selected_palette = "amber"
        elif selected_type == "portfolio" or any(word in prompt_context for word in ("fashion", "thời trang", "nghệ thuật", "art")):
            selected_palette = "rose"
        elif selected_type == "agency" or any(word in prompt_context for word in ("technology", "công nghệ", "digital", "software")):
            selected_palette = "blue"
        else:
            selected_palette = ("blue", "terracotta", "night", "rose")[sum(prompt_context.encode("utf-8")) % 4]

    default_design = default_design_for_style(selected_type)

    async def produce() -> GenerationOutput:
        copy = None
        last_error = None
        for api_key in api_keys:
            try:
                copy = await generate_website(
                    payload.prompt, selected_type, selected_palette, payload.language,
                    api_key, model=option.id, provider=option.provider,
                )
                break
            except AIProviderError as error:
                last_error = error
                if error.status_code not in {401, 403}:
                    raise
        if copy is None:
            raise last_error or AIProviderError(503, "Không có API key khả dụng.")
        design = copy.design
        theme = Theme(
            palette=selected_palette,
            style=selected_type,
            language=payload.language,
            hero_layout=design.hero_layout if design else default_design["hero_layout"],
            font_pair=design.font_pair if design else default_design["font_pair"],
            surface=design.surface if design else default_design["surface"],
            radius=design.radius if design else default_design["radius"],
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
            if not hero_api_keys:
                logger.info("Skipping website hero image because Pollinations is not configured")
                refund = IMAGE_CREDITS_PER_IMAGE
            else:
                image = None
                image_error = None
                for hero_api_key in hero_api_keys:
                    try:
                        image = await generate_image(
                            copy.hero_image_prompt, "Tả thực", "16:9", hero_api_key,
                            model=hero_model, provider=hero_provider,
                        )
                        break
                    except AIProviderError as error:
                        image_error = error
                        if error.status_code not in {401, 403}:
                            break
                if image:
                    assets.append(GenerationAsset(f"hero.{image.extension}", image.content_type, image.content))
                else:
                    logger.warning(
                        "Hero image failed, refunding its credit (provider status %s)",
                        image_error.status_code if image_error else "unconfigured",
                    )
                    refund = IMAGE_CREDITS_PER_IMAGE
        return GenerationOutput(assets=tuple(assets), refund_credits=refund)

    return await start_generation_or_http_error(
        pool,
        user,
        "website",
        payload.prompt,
        {
            "provider": option.provider,
            "model": option.id,
            "website_type": selected_type,
            "palette": selected_palette,
            "language": payload.language,
            "with_hero_image": payload.with_hero_image,
        },
        website_cost(payload.with_hero_image),
        produce,
        getattr(request.state, "request_id", ""),
    )
