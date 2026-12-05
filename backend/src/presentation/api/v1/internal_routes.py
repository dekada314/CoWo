import secrets
from typing import Annotated
from uuid import UUID

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel

from src.application.llm.service import LLMProfileService
from src.core.settings import get_settings

router = APIRouter(prefix="/internal", tags=["internal"])


class ModelConfiguration(BaseModel):
    base_url: str
    api_key: str | None
    model_analyst: str
    embedding_base_url: str | None
    embedding_api_key: str | None
    model_embedding: str
    embedding_dimensions: int | None


@router.get("/users/{user_id}/model", response_model=ModelConfiguration)
@inject
async def model_configuration(
    user_id: UUID,
    service: FromDishka[LLMProfileService],
    authorization: Annotated[str | None, Header()] = None,
) -> ModelConfiguration:
    configured = get_settings().internal_service_token
    expected = configured.get_secret_value() if configured else ""
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not expected or not secrets.compare_digest(expected, supplied):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_service_token",
        )
    config = await service.resolve(user_id)
    return ModelConfiguration(
        base_url=config.base_url,
        api_key=config.api_key.get_secret_value() if config.api_key else None,
        model_analyst=config.model_analyst,
        embedding_base_url=config.embedding_base_url,
        embedding_api_key=config.embedding_api_key.get_secret_value()
        if config.embedding_api_key
        else None,
        model_embedding=config.model_embedding,
        embedding_dimensions=config.embedding_dimensions,
    )
