from pydantic import BaseModel, Field, EmailStr, ConfigDict, field_validator
from typing import Literal


class CreateSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    customer_name: str = Field(min_length=1, max_length=20)
    phone: str = Field(min_length=1, max_length=20)
    email: EmailStr | None = None
    order_details: str = Field(min_length=1)


class ReadSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_name: str
    phone: str
    order_details: str
    status: Literal["new", "processing", "done"]


class StatusUpdateSchema(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal["new", "processing", "done"]


class RegistrationSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: EmailStr
    password: str = Field(min_length=8, max_length=20)
    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value):
        return value.lower()


class LoginSchema(BaseModel):
    email: EmailStr
    password: str
    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value):
        return value.lower()


class UserResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr


class TokenResponseSchema(BaseModel):
    access_token: str
    token_type: str
