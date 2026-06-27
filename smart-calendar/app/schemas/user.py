"""
用户相关的 Pydantic 数据模型
定义 API 请求和响应的数据结构，FastAPI 自动校验格式。
"""
from pydantic import BaseModel, field_validator, Field
import re


# ── 基础验证函数 ────────────────────────────────
def _is_valid_email(email: str) -> bool:
    """简单的邮箱格式验证，避免引入额外依赖"""
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(pattern, email) is not None


# ── 请求模型 ────────────────────────────────────
class UserCreate(BaseModel):
    """注册请求"""
    email: str = Field(..., description="用户邮箱")
    password: str = Field(
        ..., min_length=6, max_length=128,
        description="密码，6-128 位"
    )

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if not _is_valid_email(v):
            raise ValueError("邮箱格式不正确")
        return v


class UserLogin(BaseModel):
    """登录请求"""
    email: str = Field(..., description="用户邮箱")
    password: str = Field(..., description="密码")


# ── 响应模型 ────────────────────────────────────
class UserResponse(BaseModel):
    """返回给前端的用户信息（绝不包含密码！）"""
    id: int
    email: str

    model_config = {"from_attributes": True}  # 允许从 ORM 对象直接转换


class TokenResponse(BaseModel):
    """登录成功返回的令牌"""
    access_token: str
    token_type: str = "bearer"
