import json
from typing import Literal

import anyio
from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.api.generation_common import start_generation_or_http_error
from app.core.ai_models import resolve_model_option
from app.core.credits import video_cost
from app.core.dependencies import DbPool, VerifiedUser
from app.services.ai_video import MODEL, generate_video
from app.services.generations import GenerationAsset, GenerationOutput
from app.services.ai_errors import AIProviderError
from app.services import provider_keys, model_settings
from app.services.video_readiness import provider_reachable


router = APIRouter(prefix="/api/video", tags=["video generation"])

ALLOWED_RATIOS = {"16:9", "9:16", "1:1", "4:3", "3:4", "21:9"}


class VideoPromptRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    model: str = MODEL
    aspect_ratio: str = "16:9"
    duration: int = Field(default=5, ge=4, le=12)
    audio_enabled: bool = True
    audio_style: Literal["auto", "music", "ambient", "voiceover", "music_voiceover"] = "auto"
    voice_language: Literal["vi", "en", "ja", "ko"] = "vi"
    voice_style: Literal["female_warm", "female_bright", "male_deep", "male_natural", "neutral"] = "female_warm"
    narration: str = Field(default="", max_length=500)

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        prompt = value.strip()
        if not prompt:
            raise ValueError("Nhập mô tả video trước khi tạo.")
        return prompt

    @field_validator("aspect_ratio")
    @classmethod
    def aspect_ratio_must_be_supported(cls, value: str) -> str:
        if value not in ALLOWED_RATIOS:
            raise ValueError("Tỷ lệ khung hình video không được hỗ trợ.")
        return value


def _read_prompt_request(body: object) -> VideoPromptRequest:
    try:
        return VideoPromptRequest.model_validate(body)
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=error.errors(include_context=False),
        ) from error


async def _check_readiness(pool, model_option) -> tuple[bool, str, list[str]]:
    enabled = await anyio.to_thread.run_sync(model_settings.video_model_enabled, pool, model_option.id)
    if not enabled:
        return False, "Model video n\u00e0y hi\u1ec7n \u0111\u00e3 \u0111\u01b0\u1ee3c qu\u1ea3n tr\u1ecb vi\u00ean t\u1eaft.", []
    api_keys = await anyio.to_thread.run_sync(provider_keys.resolve_provider_keys, pool, model_option.provider)
    if not api_keys:
        return False, "Nh\u00e0 cung c\u1ea5p video ch\u01b0a \u0111\u01b0\u1ee3c c\u1ea5u h\u00ecnh API key.", []
    if not await provider_reachable(model_option.provider):
        return False, "Kh\u00f4ng k\u1ebft n\u1ed1i \u0111\u01b0\u1ee3c nh\u00e0 cung c\u1ea5p video l\u00fac n\u00e0y. H\u00e3y th\u1eed l\u1ea1i sau.", []
    return True, "Nh\u00e0 cung c\u1ea5p s\u1eb5n s\u00e0ng.", api_keys


@router.get("/readiness")
async def video_readiness(
    user: VerifiedUser,
    pool: DbPool,
    model: str = Query(min_length=1, max_length=150),
) -> dict[str, object]:
    option = resolve_model_option("video", model)
    if option is None:
        return {"ready": False, "message": "Model video kh\u00f4ng h\u1ee3p l\u1ec7 ho\u1eb7c \u0111\u00e3 t\u1eaft."}
    ready, message, _ = await _check_readiness(pool, option)
    return {"ready": ready, "message": message}


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def create_video(
    request: Request,
    user: VerifiedUser,
    pool: DbPool,
) -> dict[str, object]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Gửi yêu cầu JSON để tạo video.",
        )
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nội dung yêu cầu JSON không hợp lệ.",
        ) from error

    payload = _read_prompt_request(body)
    model_option = resolve_model_option("video", payload.model)
    if model_option is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Model video không được hỗ trợ.",
        )
    ready, readiness_message, api_keys = await _check_readiness(pool, model_option)
    if not ready:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=readiness_message)

    async def produce_video() -> GenerationOutput:
        video = None
        last_error = None
        for api_key in api_keys:
            try:
                video = await generate_video(
                    payload.prompt, payload.aspect_ratio, payload.duration, model_option.id,
                    audio_enabled=payload.audio_enabled if model_option.provider == "kie" else False,
                    audio_style=payload.audio_style, voice_language=payload.voice_language,
                    voice_style=payload.voice_style, narration=payload.narration, api_key=api_key,
                )
                break
            except AIProviderError as error:
                last_error = error
                if error.status_code not in {401, 403}:
                    raise
        if video is None:
            raise last_error or AIProviderError(503, "Không có API key khả dụng.")
        return GenerationOutput(
            assets=(GenerationAsset("video.mp4", "video/mp4", video),)
        )

    return await start_generation_or_http_error(
        pool,
        user,
        "video",
        payload.prompt,
        {
            "renderer": model_option.provider,
            "model": model_option.id,
            "aspect_ratio": payload.aspect_ratio,
            "duration": payload.duration,
            "audio_enabled": payload.audio_enabled if model_option.provider == "kie" else False,
            "audio_style": payload.audio_style,
            "voice_language": payload.voice_language,
            "voice_style": payload.voice_style,
            "narration": payload.narration if payload.audio_style in {"voiceover", "music_voiceover"} else "",
        },
        video_cost(payload.duration),
        produce_video,
        getattr(request.state, "request_id", ""),
    )
