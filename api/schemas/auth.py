from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=100)


class ProfileUpdateRequest(BaseModel):
    name: str
    company_name: str | None = None
    contact_phone: str | None = None
    account_key: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str
    connection_id: str | None = None


class PromptOptimizerRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    goal: str | None = None
    constraints: str | None = None
    mode: str | None = None


class PromptOptimizerResponse(BaseModel):
    status: str
    message: str
    mode: str
    prompt: str
    goal: str | None = None
    constraints: str | None = None
    optimized_prompt: str | None = None
