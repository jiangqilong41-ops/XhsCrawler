# -*- coding: utf-8 -*-

from fastapi import APIRouter, Depends

from ..auth import User, user_required
from ..schemas.auth import PromptOptimizerRequest, PromptOptimizerResponse


router = APIRouter(prefix="/prompt-optimizer", tags=["prompt-optimizer"])


@router.post("/optimize", response_model=PromptOptimizerResponse)
def optimize_prompt_placeholder(
    request: PromptOptimizerRequest,
    current_user: User = Depends(user_required()),
):
    mode = request.mode or "optimize-user-prompt"
    return PromptOptimizerResponse(
        status="pending_integration",
        message=(
            f"提示词优化接口已完成登录保护与接口占位，当前用户 {current_user.username} "
            "可访问该入口；真实优化能力后续再接入。"
        ),
        mode=mode,
        prompt=request.prompt,
        goal=request.goal,
        constraints=request.constraints,
        optimized_prompt=None,
    )
