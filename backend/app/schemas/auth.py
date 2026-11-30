"""Authentication related Pydantic schemas.

- `Login` is used for the OAuth2 password flow (email + password).
- `Token` is the response model containing the JWT.
- `TokenData` is an internal helper used when decoding the token.
"""

from pydantic import BaseModel, EmailStr
from typing import Optional

class Login(BaseModel):
    """User info returned by /auth/me (safe fields only)."""
    email: EmailStr
    full_name: str
    role: str
    is_active: bool

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    sub: Optional[str] = None  # user id (as string)
    role: Optional[str] = None
