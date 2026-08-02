from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models import User
from app.schemas import (
    LoginRequest,
    OwnPasswordChange,
    TokenResponse,
    UserSummary,
)
from app.services.audit_service import record_audit


router = APIRouter(prefix="/auth", tags=["Authentication"])


def authenticate(
    db: Session,
    username: str,
    password: str,
) -> User:
    user = db.scalar(
        select(User).where(
            User.username == username.strip().lower()
        )
    )
    if (
        not user
        or not user.is_active
        or not verify_password(password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    return user


def token_response(user: User) -> TokenResponse:
    token, expires_in = create_access_token(
        user.public_id,
        user.role.value,
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserSummary.model_validate(user),
    )


def complete_login(db: Session, user: User) -> TokenResponse:
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return token_response(user)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return complete_login(
        db,
        authenticate(db, payload.username, payload.password),
    )


@router.post("/token", response_model=TokenResponse)
def oauth_token(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    return complete_login(
        db,
        authenticate(db, form.username, form.password),
    )


@router.get("/me", response_model=UserSummary)
def me(
    current_user: User = Depends(get_current_user),
) -> UserSummary:
    return UserSummary.model_validate(current_user)


@router.post("/change-password", response_model=UserSummary)
def change_password(
    payload: OwnPasswordChange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserSummary:
    if not verify_password(
        payload.current_password,
        current_user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be different",
        )

    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    current_user.updated_at = datetime.now(timezone.utc)

    record_audit(
        db,
        actor=current_user,
        action="password_changed",
        detail=f"{current_user.full_name} changed their password.",
        event_data={"user_public_id": current_user.public_id},
    )

    db.commit()
    db.refresh(current_user)
    return UserSummary.model_validate(current_user)
