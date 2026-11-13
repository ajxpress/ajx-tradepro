from typing import Optional

from pydantic import BaseModel, Field, model_validator


class LoginRequest(BaseModel):
    username: Optional[str] = Field(default=None, description="Legacy username value")
    email: Optional[str] = Field(default=None, description="Preferred user email")
    password: str

    @model_validator(mode="before")
    @classmethod
    def normalize_identifier(cls, data):
        if isinstance(data, dict):
            if data.get("email") is None and data.get("username") is not None:
                data["email"] = data["username"]
            if data.get("username") is None and data.get("email") is not None:
                data["username"] = data["email"]
        return data

    @model_validator(mode="after")
    def validate_identifier(self):
        if not self.username and not self.email:
            raise ValueError("Either username or email must be provided")
        if not self.username:
            self.username = self.email
        if not self.email:
            self.email = self.username
        return self


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"