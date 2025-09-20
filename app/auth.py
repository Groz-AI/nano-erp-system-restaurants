"""
Authentication and Authorization system for the Restaurant ERP
Handles user sessions, role-based access control, and permissions
"""

from functools import wraps
from typing import Optional, List
from fastapi import Request, HTTPException, Depends
from fastapi.responses import RedirectResponse
from sqlmodel import Session, select
from app.db import get_session
from app import models as m
import logging

logger = logging.getLogger(__name__)


class AuthService:
    """Service to handle authentication and authorization"""
    
    @staticmethod
    def get_current_user(request: Request, session: Session) -> Optional[m.User]:
        """Get current user from session"""
        user_id = request.session.get("user_id")
        if not user_id:
            return None
        
        user = session.get(m.User, user_id)
        return user
    
    @staticmethod
    def login_user(request: Request, user: m.User):
        """Log in a user by setting session"""
        request.session["user_id"] = user.id
        request.session["user_role"] = user.role.value
        request.session["user_name"] = user.username
    
    @staticmethod
    def logout_user(request: Request):
        """Log out current user"""
        request.session.clear()
    
    @staticmethod
    def has_permission(user: m.User, required_roles: List[m.UserRole]) -> bool:
        """Check if user has required role permissions"""
        if not user or not user.active:
            return False
        
        # Admin has access to everything
        if user.role == m.UserRole.admin:
            return True
        
        return user.role in required_roles
    
    @staticmethod
    def require_auth(required_roles: List[m.UserRole] = None):
        """Decorator to require authentication and optional role permissions"""
        def decorator(func):
            @wraps(func)
            async def wrapper(request: Request, session: Session = Depends(get_session), *args, **kwargs):
                user = AuthService.get_current_user(request, session)
                
                if not user:
                    # Redirect to login page
                    return RedirectResponse(url="/auth/login", status_code=303)
                
                if required_roles and not AuthService.has_permission(user, required_roles):
                    raise HTTPException(status_code=403, detail="Insufficient permissions")
                
                # Add user to kwargs for the route handler
                kwargs['current_user'] = user
                return await func(request, session, *args, **kwargs)
            return wrapper
        return decorator


def get_current_user_dependency(request: Request, session: Session = Depends(get_session)) -> Optional[m.User]:
    """FastAPI dependency to get current user"""
    return AuthService.get_current_user(request, session)


def require_roles(*roles: m.UserRole):
    """Dependency to require specific roles"""
    def dependency(request: Request, session: Session = Depends(get_session)) -> m.User:
        user = AuthService.get_current_user(request, session)
        
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        if not AuthService.has_permission(user, list(roles)):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        
        return user
    
    return dependency


# Role-specific dependencies
require_admin = require_roles(m.UserRole.admin)
require_manager = require_roles(m.UserRole.admin, m.UserRole.manager)
require_staff = require_roles(m.UserRole.admin, m.UserRole.manager, m.UserRole.staff)
require_finance = require_roles(m.UserRole.admin, m.UserRole.finance)
require_delivery = require_roles(m.UserRole.admin, m.UserRole.manager, m.UserRole.delivery_staff)


class PermissionChecker:
    """Helper class to check permissions in templates"""
    
    def __init__(self, user: Optional[m.User]):
        self.user = user
    
    def can_access_admin(self) -> bool:
        return self.user and self.user.role == m.UserRole.admin
    
    def can_access_finance(self) -> bool:
        return self.user and self.user.role in [m.UserRole.admin, m.UserRole.finance]
    
    def can_manage_orders(self) -> bool:
        return self.user and self.user.role in [m.UserRole.admin, m.UserRole.manager, m.UserRole.staff]
    
    def can_manage_inventory(self) -> bool:
        return self.user and self.user.role in [m.UserRole.admin, m.UserRole.manager]
    
    def can_manage_customers(self) -> bool:
        return self.user and self.user.role in [m.UserRole.admin, m.UserRole.manager, m.UserRole.staff]
    
    def can_manage_delivery(self) -> bool:
        return self.user and self.user.role in [m.UserRole.admin, m.UserRole.manager, m.UserRole.delivery_staff]
    
    def can_view_reports(self) -> bool:
        return self.user and self.user.role in [m.UserRole.admin, m.UserRole.manager, m.UserRole.finance]


def get_permission_checker(user: Optional[m.User]) -> PermissionChecker:
    """Get permission checker for templates"""
    return PermissionChecker(user)
