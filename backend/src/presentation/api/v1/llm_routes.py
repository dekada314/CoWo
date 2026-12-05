from typing import Annotated

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import APIRouter, Depends, HTTPException, status

from src.application.llm.contracts import LLMProfileUpdate, LLMProfileView
from src.application.llm.service import LLMProfileService
from src.presentation.api.dependencies.auth import (
    AuthenticatedUser,
    require_user,
)

router = APIRouter(prefix="/llm", tags=["llm"])


@router.get("/settings", response_model=LLMProfileView)
@inject
async def get_llm_settings(
    service: FromDishka[LLMProfileService],
    user: Annotated[AuthenticatedUser, Depends(require_user)],
) -> LLMProfileView:
    return await service.get(user.id)


@router.put("/settings", response_model=LLMProfileView)
@inject
async def update_llm_settings(
    data: LLMProfileUpdate,
    service: FromDishka[LLMProfileService],
    user: Annotated[AuthenticatedUser, Depends(require_user)],
) -> LLMProfileView:
    try:
        return await service.update(user.id, data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.delete("/settings", response_model=LLMProfileView)
@inject
async def reset_llm_settings(
    service: FromDishka[LLMProfileService],
    user: Annotated[AuthenticatedUser, Depends(require_user)],
) -> LLMProfileView:
    return await service.reset(user.id)
