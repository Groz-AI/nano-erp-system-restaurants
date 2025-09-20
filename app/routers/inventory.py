from __future__ import annotations

from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.templating import Jinja2Templates
from fastapi.responses import JSONResponse, RedirectResponse
from sqlmodel import Session, select, func
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

from ..db import get_session
from .. import models as m
from ..services import CategoryService
from ..auth import require_manager

router = APIRouter()

templates = Jinja2Templates(directory=str(__import__("pathlib").Path(__file__).resolve().parents[1] / "templates"))


@router.get("/")
def inventory_home(request: Request, session: Session = Depends(get_session)):
    items = session.exec(select(m.Item)).all()
    suppliers = session.exec(select(m.Supplier)).all()
    
    # Get hierarchical category structure
    category_hierarchy = CategoryService.get_category_hierarchy(session)
    
    # Get stock levels for items
    stock_query = (
        select(m.Item.id, func.coalesce(func.sum(m.StockMovement.qty), 0.0).label('stock_level'))
        .select_from(m.Item)
        .outerjoin(m.StockMovement, m.StockMovement.item_id == m.Item.id)
        .group_by(m.Item.id)
    )
    stock_levels = {item_id: stock for item_id, stock in session.exec(stock_query).all()}
    
    return templates.TemplateResponse("inventory/index.html", {
        "request": request, 
        "items": items, 
        "category_hierarchy": category_hierarchy,
        "suppliers": suppliers,
        "stock_levels": stock_levels
    })


@router.get("/categories")
def categories_management(request: Request, session: Session = Depends(get_session)):
    """Category management page"""
    categories = session.exec(select(m.Category).order_by(m.Category.name_en)).all()
    return templates.TemplateResponse(
        "inventory/categories.html",
        {
            "request": request,
            "categories": categories,
        },
    )


@router.post("/item")
def add_item(name: str = Form(...), price: float = Form(0.0), cost: float = Form(0.0), sku: str = Form(""), category_id: Optional[int] = Form(None), is_menu_item: bool = Form(True), session: Session = Depends(get_session)):
    item = m.Item(name=name, price=price, cost=cost, sku=sku or None, category_id=category_id, is_menu_item=is_menu_item)
    session.add(item)
    session.commit()
    return RedirectResponse(url="/inventory", status_code=303)


@router.post("/supplier")
def add_supplier(name: str = Form(...), phone: str = Form(""), session: Session = Depends(get_session)):
    supplier = m.Supplier(name=name, phone=phone)
    session.add(supplier)
    session.commit()
    return RedirectResponse(url="/inventory", status_code=303)


@router.post("/item/{item_id}/deactivate")
def deactivate_item(item_id: int, session: Session = Depends(get_session)):
    """Deactivate an item"""
    item = session.get(m.Item, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    
    item.active = False
    session.add(item)
    session.commit()
    
    return RedirectResponse(url="/inventory", status_code=303)


@router.post("/item/{item_id}/activate")
def activate_item(item_id: int, session: Session = Depends(get_session)):
    """Activate an item"""
    item = session.get(m.Item, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    
    item.active = True
    session.add(item)
    session.commit()
    
    return RedirectResponse(url="/inventory", status_code=303)


# Category Management APIs
class CategoryCreate(BaseModel):
    name_en: str
    name_ar: str
    description: Optional[str] = None
    is_active: bool = True

class CategoryUpdate(BaseModel):
    name_en: Optional[str] = None
    name_ar: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

@router.get("/api/categories")
def get_categories_api(session: Session = Depends(get_session)):
    """Get all categories with bilingual names via API"""
    categories = session.exec(select(m.Category).where(m.Category.is_active == True)).all()
    return JSONResponse({
        "categories": [
            {
                "id": cat.id,
                "name_en": cat.name_en,
                "name_ar": cat.name_ar,
                "description": cat.description,
                "is_active": cat.is_active,
                "created_at": cat.created_at.isoformat() if cat.created_at else None
            } for cat in categories
        ]
    })

@router.post("/categories")
def create_category(
    category_data: CategoryCreate,
    session: Session = Depends(get_session),
    current_user = Depends(require_manager)
):
    """Create a new category"""
    category = m.Category(
        name_en=category_data.name_en,
        name_ar=category_data.name_ar,
        description=category_data.description,
        is_active=category_data.is_active
    )
    session.add(category)
    session.commit()
    session.refresh(category)
    
    return JSONResponse({
        "id": category.id,
        "name_en": category.name_en,
        "name_ar": category.name_ar,
        "description": category.description,
        "is_active": category.is_active,
        "created_at": category.created_at.isoformat()
    })

@router.put("/api/categories/{category_id}")
@router.post("/api/categories/{category_id}")
def update_category(
    category_id: int,
    name_en: str = Form(...),
    name_ar: str = Form(...),
    description: Optional[str] = Form(None),
    is_active: bool = Form(False),
    session: Session = Depends(get_session),
    current_user: m.User = Depends(require_manager)
):
    """Update a category (manager only)"""
    category = session.get(m.Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    # Update fields
    category.name_en = name_en
    category.name_ar = name_ar
    category.description = description
    category.is_active = is_active
    category.updated_at = datetime.utcnow()
    session.add(category)
    session.commit()
    
    return JSONResponse({
        "id": category.id,
        "name_en": category.name_en,
        "name_ar": category.name_ar,
        "description": category.description,
        "is_active": category.is_active,
        "updated_at": category.updated_at.isoformat()
    })

@router.delete("/categories/{category_id}")
def deactivate_category(
    category_id: int,
    session: Session = Depends(get_session),
    current_user = Depends(require_manager)
):
    """Deactivate a category (soft delete)"""
    category = session.get(m.Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    category.is_active = False
    category.updated_at = datetime.utcnow()
    session.add(category)
    session.commit()
    
    return JSONResponse({"message": "Category deactivated successfully"})

@router.post("/category")
def add_category_form(
    name_en: str = Form(...),
    name_ar: str = Form(...), 
    description: str = Form(""),
    session: Session = Depends(get_session)
):
    """Form-based category creation for web UI"""
    category = m.Category(
        name_en=name_en,
        name_ar=name_ar,
        description=description or None,
        is_active=True
    )
    session.add(category)
    session.commit()
    return RedirectResponse(url="/inventory/categories", status_code=303)

@router.get("/api/categories/{category_id}")
def get_category_by_id(category_id: int, session: Session = Depends(get_session)):
    """Get a single category by ID"""
    category = session.get(m.Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    return {
        "id": category.id,
        "name_en": category.name_en,
        "name_ar": category.name_ar,
        "description": category.description,
        "is_active": category.is_active,
        "created_at": category.created_at.isoformat() if category.created_at else None
    }

@router.post("/api/categories/{category_id}/activate")
def activate_category(
    category_id: int,
    session: Session = Depends(get_session)
):
    """Activate a category"""
    category = session.get(m.Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    category.is_active = True
    category.updated_at = datetime.utcnow()
    session.add(category)
    session.commit()
    
    return RedirectResponse(url="/inventory/categories", status_code=303)

@router.post("/api/categories/{category_id}/deactivate")
def deactivate_category_form(
    category_id: int,
    session: Session = Depends(get_session)
):
    """Deactivate a category via form"""
    category = session.get(m.Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    category.is_active = False
    category.updated_at = datetime.utcnow()
    session.add(category)
    session.commit()
    
    return RedirectResponse(url="/inventory/categories", status_code=303)

@router.get("/items-by-category/{category_id}")
def get_items_by_category(category_id: int, session: Session = Depends(get_session)):
    """Get all active menu items for a specific category"""
    items = session.exec(
        select(m.Item)
        .where(m.Item.category_id == category_id)
        .where(m.Item.active == True)
        .where(m.Item.is_menu_item == True)
    ).all()
    
    return JSONResponse({
        "items": [
            {
                "id": item.id,
                "name": item.name,
                "price": item.price,
                "sku": item.sku,
                "category_id": item.category_id
            } for item in items
        ]
    })

@router.post("/stock")
def stock_movement(item_id: int = Form(...), qty: float = Form(...), movement_type: m.StockMovementType = Form(...), reference: str = Form(""), session: Session = Depends(get_session)):
    move = m.StockMovement(item_id=item_id, qty=qty, movement_type=movement_type, reference=reference or None)
    session.add(move)
    session.commit()
    return RedirectResponse(url="/inventory", status_code=303)
