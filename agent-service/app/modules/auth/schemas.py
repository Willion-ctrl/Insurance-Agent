from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Username = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, min_length=3, max_length=32,
    pattern=r"^[a-zA-Z0-9_]+$",
)]
Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=160,
    pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$",
)]


class RegisterRequest(BaseModel):
    username: Username
    email: Email
    password: str = Field(min_length=8, max_length=128)
    display_name: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100,
    )] | None = None


class LoginRequest(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    username: str
    email: str
    display_name: str | None = Field(serialization_alias="displayName")


class SessionResponse(BaseModel):
    user: UserResponse
