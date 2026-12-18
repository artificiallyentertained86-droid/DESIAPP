from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.codes import CodeSender, get_code_sender
from app.auth.otp import contact_from, request_code, verify_code
from app.auth.tokens import issue_tokens, revoke_refresh_token, rotate_refresh_token
from app.core.security import ip_limit
from app.db.session import get_db
from app.schemas.food import Language
from app.schemas.me import UserOut, user_out

router = APIRouter(prefix="/auth", tags=["auth"])


class OtpRequestIn(BaseModel):
    email: str | None = Field(None, max_length=254, examples=["ayesha@example.com"])
    phone: str | None = Field(None, max_length=20, description="Not enabled yet (SMS)")


class OtpVerifyIn(OtpRequestIn):
    code: str = Field(..., pattern=r"^\s*\d{6}\s*$", examples=["123456"])
    consent: bool = Field(False, description="Privacy notice accepted (needed for a new user)")
    language: Language | None = Field(None, description="Language for a new user")


class RefreshIn(BaseModel):
    refresh_token: str = Field(..., min_length=20, max_length=200)


class TokensOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the access token expires")
    is_new_user: bool = False
    user: UserOut


@router.post(
    "/otp/request",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(ip_limit("code_request"))],
)
def otp_request(
    body: OtpRequestIn,
    db: Session = Depends(get_db),
    sender: CodeSender = Depends(get_code_sender),
) -> Response:
    """Send a 6-digit sign-in code by email. The answer is the same whether or not the
    email already has an account."""
    request_code(db, contact_from(body.email, body.phone), sender)
    return Response(status_code=204)


@router.post(
    "/otp/verify", response_model=TokensOut, dependencies=[Depends(ip_limit("code_check"))]
)
def otp_verify(body: OtpVerifyIn, db: Session = Depends(get_db)) -> TokensOut:
    """Exchange the code for tokens. A new user must send `consent: true`."""
    contact = contact_from(body.email, body.phone)
    user, is_new = verify_code(db, contact, body.code, consent=body.consent, language=body.language)
    pair = issue_tokens(db, user)
    db.commit()
    return TokensOut(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
        is_new_user=is_new,
        user=user_out(user),
    )


@router.post("/refresh", response_model=TokensOut, dependencies=[Depends(ip_limit("refresh"))])
def refresh(body: RefreshIn, db: Session = Depends(get_db)) -> TokensOut:
    """Swap a refresh token for a new pair. The old refresh token stops working."""
    user, pair = rotate_refresh_token(db, body.refresh_token)
    return TokensOut(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
        user=user_out(user),
    )


@router.post("/logout", status_code=204, response_class=Response)
def logout(body: RefreshIn, db: Session = Depends(get_db)) -> Response:
    """Revoke a refresh token. Access tokens end on their own within 15 minutes."""
    revoke_refresh_token(db, body.refresh_token)
    return Response(status_code=204)
