"""
Pydantic 请求 / 响应模型
"""
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    username: str = Field(
        min_length=3, max_length=20,
        description="用户名，3-20 位"
    )
    password: str = Field(
        min_length=6,
        description="密码，至少 6 位，必须包含字母和数字"
    )


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class UserInfo(BaseModel):
    id: int
    username: str


class MessageResponse(BaseModel):
    message: str
