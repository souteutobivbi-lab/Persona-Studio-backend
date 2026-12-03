"""
api/routes/auth.py
Register, login, me.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlmodel import Session, select

from ..db import User, get_session
from ..auth import hash_password, verify_password, create_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email:        str
    password:     str
    display_name: str = ""


class TokenResponse(BaseModel):
    access_token: str
    token_type:   str = "bearer"
    user_id:      int
    email:        str
    display_name: str
    credits:      int
    plan:         str


@router.post("/register", response_model=TokenResponse)
def register(body: RegisterRequest, session: Session = Depends(get_session)):
    existing = session.exec(select(User).where(User.email == body.email)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(
        email=body.email,
        hashed_pw=hash_password(body.password),
        display_name=body.display_name or body.email.split("@")[0],
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return TokenResponse(
        access_token=create_token(user.id, user.email),
        user_id=user.id, email=user.email,
        display_name=user.display_name,
        credits=user.credits, plan=user.plan,
    )


@router.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == form.username)).first()
    if not user or not verify_password(form.password, user.hashed_pw):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(
        access_token=create_token(user.id, user.email),
        user_id=user.id, email=user.email,
        display_name=user.display_name,
        credits=user.credits, plan=user.plan,
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "user_id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "credits": user.credits,
        "plan": user.plan,
        "created_at": user.created_at,
    }


ADMIN_SECRET = __import__("os").getenv("ADMIN_SECRET", "")

@router.post("/admin/add-credits")
def admin_add_credits(body: dict, session: Session = Depends(get_session)):
    """Add credits to a user. Requires ADMIN_SECRET header or env var match."""
    if not ADMIN_SECRET or body.get("secret") != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Forbidden")
    user = session.exec(select(User).where(User.email == body.get("email", ""))).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.credits += int(body.get("credits", 0))
    session.add(user); session.commit()
    return {"email": user.email, "credits": user.credits}
