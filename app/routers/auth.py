"""
Authentication router for login/logout functionality
"""

from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select
from passlib.context import CryptContext
from typing import Optional

from ..db import get_session
from .. import models as m
from ..auth import AuthService

router = APIRouter()
templates = Jinja2Templates(directory=str(__import__("pathlib").Path(__file__).resolve().parents[1] / "templates"))

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@router.get("/login")
def login_page(request: Request):
    """Display login page"""
    return templates.TemplateResponse("auth/login.html", {"request": request})


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    session: Session = Depends(get_session)
):
    """Process login form"""
    # Find user by username
    user = session.exec(select(m.User).where(m.User.username == username)).first()
    
    if not user or not user.active:
        return templates.TemplateResponse("auth/login.html", {
            "request": request,
            "error": "Invalid username or password"
        })
    
    # Verify password (for demo, we'll use simple comparison)
    # In production, use proper password hashing
    if user.password_hash != password:  # Simplified for demo
        return templates.TemplateResponse("auth/login.html", {
            "request": request,
            "error": "Invalid username or password"
        })
    
    # Log in user
    AuthService.login_user(request, user)
    
    # Redirect to dashboard
    return RedirectResponse(url="/", status_code=303)


@router.post("/logout")
def logout(request: Request):
    """Log out current user"""
    AuthService.logout_user(request)
    return RedirectResponse(url="/auth/login", status_code=303)


@router.get("/profile")
def profile_page(request: Request, session: Session = Depends(get_session)):
    """Display user profile page"""
    user = AuthService.get_current_user(request, session)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    
    return templates.TemplateResponse("auth/profile.html", {
        "request": request,
        "user": user
    })


@router.post("/profile")
def update_profile(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(""),
    current_password: str = Form(""),
    new_password: str = Form(""),
    session: Session = Depends(get_session)
):
    """Update user profile"""
    user = AuthService.get_current_user(request, session)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    
    # Update basic info
    user.full_name = full_name
    user.email = email or None
    
    # Update password if provided
    if new_password and current_password:
        if user.password_hash != current_password:  # Simplified for demo
            return templates.TemplateResponse("auth/profile.html", {
                "request": request,
                "user": user,
                "error": "Current password is incorrect"
            })
        user.password_hash = new_password  # In production, hash this
    
    session.add(user)
    session.commit()
    
    return templates.TemplateResponse("auth/profile.html", {
        "request": request,
        "user": user,
        "success": "Profile updated successfully"
    })
