from fastapi import FastAPI, Request, Depends, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from contextlib import asynccontextmanager
from sqlmodel import Session
from starlette.middleware.sessions import SessionMiddleware

from .routers import pos, inventory, crm, admin, finance, auth, delivery
from .db import create_db_and_tables, get_session
from .middleware import error_handling_middleware
from .websockets import websocket_endpoint
from .auth import get_current_user_dependency, get_permission_checker

app = FastAPI(
    title="Restaurant ERP System",
    version="2.0.0",
    description="A comprehensive restaurant management system with POS, inventory, CRM, finance, and reporting modules"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add session middleware for authentication
app.add_middleware(SessionMiddleware, secret_key="your-secret-key-change-in-production")

# Add custom error handling middleware
app.middleware("http")(error_handling_middleware)

# Mount static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Templates
templates = Jinja2Templates(directory="app/templates")

# Include routers
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(pos.router, prefix="/pos", tags=["POS"])
app.include_router(inventory.router, prefix="/inventory", tags=["Inventory"])
app.include_router(crm.router, prefix="/crm", tags=["CRM & Delivery"])
app.include_router(admin.router, prefix="/admin", tags=["Admin"])
app.include_router(finance.router, prefix="/finance", tags=["Finance"])
app.include_router(delivery.router, prefix="/delivery", tags=["Delivery"])

@app.on_event("startup")
def startup_event():
    """Initialize database on startup"""
    create_db_and_tables()

@app.get("/")
def dashboard(
    request: Request, 
    session: Session = Depends(get_session),
    current_user = Depends(get_current_user_dependency)
):
    """Main dashboard with authentication"""
    if not current_user:
        return RedirectResponse(url="/auth/login", status_code=303)
    
    # Get permission checker for template
    permissions = get_permission_checker(current_user)
    
    return templates.TemplateResponse("index.html", {
        "request": request,
        "current_user": current_user,
        "permissions": permissions
    })

@app.get("/health")
def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "version": "2.0.0"}

@app.websocket("/ws/{channel}")
async def websocket_channel_endpoint(websocket: WebSocket, channel: str):
    """WebSocket endpoint for real-time updates by channel"""
    await websocket_endpoint(websocket, channel)

@app.websocket("/ws")
async def websocket_general_endpoint(websocket: WebSocket):
    """General WebSocket endpoint for real-time updates"""
    await websocket_endpoint(websocket, "all")
