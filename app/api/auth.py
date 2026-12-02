from typing import Annotated, Literal

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, ValidationError, model_validator

from app.config import Settings


bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedPrincipal(BaseModel):
    subject: str = Field(validation_alias="sub", min_length=1)
    role: Literal["customer", "refund_approver"]
    customer_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def require_customer_id_for_customer_role(self):
        if self.role == "customer" and self.customer_id is None:
            raise ValueError("Customer tokens must include a customer_id claim.")
        return self


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or missing bearer credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_principal(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> AuthenticatedPrincipal:
    public_key = Settings.AUTH_JWT_PUBLIC_KEY.replace("\\n", "\n")
    issuer = Settings.AUTH_JWT_ISSUER
    audience = Settings.AUTH_JWT_AUDIENCE
    if not public_key or not issuer or not audience:
        raise HTTPException(
            status_code=503,
            detail="Bearer authentication is not configured.",
        )
    if credentials is None:
        raise _unauthorized()

    try:
        claims = jwt.decode(
            credentials.credentials,
            public_key,
            algorithms=["RS256"],
            issuer=issuer,
            audience=audience,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
        return AuthenticatedPrincipal.model_validate(claims)
    except (jwt.PyJWTError, ValidationError, TypeError, ValueError) as error:
        raise _unauthorized() from error


def require_customer(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> int:
    if principal.role != "customer" or principal.customer_id is None:
        raise HTTPException(status_code=403, detail="Customer access is required.")
    return principal.customer_id


def require_refund_approver(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> None:
    if principal.role != "refund_approver":
        raise HTTPException(status_code=403, detail="Refund approver access is required.")
