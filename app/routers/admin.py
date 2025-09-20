from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select
from datetime import datetime
from typing import Optional

from ..db import get_session
from .. import models as m
from ..services import DiscountService

router = APIRouter()

templates = Jinja2Templates(directory=str(__import__("pathlib").Path(__file__).resolve().parents[1] / "templates"))


@router.get("/")
def admin_home(request: Request, session: Session = Depends(get_session)):
    tax = session.exec(select(m.TaxSetting)).first()
    service = session.exec(select(m.ServiceChargeSetting)).first()
    
    # Get discounts for management
    discounts = session.exec(select(m.Discount).order_by(m.Discount.created_at.desc())).all()
    
    # Get categories and items for discount creation
    categories = session.exec(select(m.Category)).all()
    items = session.exec(select(m.Item)).all()
    
    return templates.TemplateResponse("admin/index.html", {
        "request": request, 
        "tax": tax, 
        "service": service,
        "discounts": discounts,
        "categories": categories,
        "items": items
    })


@router.post("/settings")
def save_settings(tax_rate: float = Form(0.15), service_rate: float = Form(0.10), session: Session = Depends(get_session)):
    tax = session.exec(select(m.TaxSetting)).first()
    if not tax:
        tax = m.TaxSetting(rate=tax_rate)
        session.add(tax)
    else:
        tax.rate = tax_rate
        session.add(tax)

    service = session.exec(select(m.ServiceChargeSetting)).first()
    if not service:
        service = m.ServiceChargeSetting(rate=service_rate)
        session.add(service)
    else:
        service.rate = service_rate
        session.add(service)

    session.commit()
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/discount")
def create_discount(
    name: str = Form(...),
    code: str = Form(...),
    discount_type: m.DiscountType = Form(...),
    scope: m.DiscountScope = Form(...),
    value: float = Form(...),
    min_order_amount: float = Form(0.0),
    max_discount_amount: Optional[float] = Form(None),
    usage_limit: Optional[int] = Form(None),
    start_date: Optional[str] = Form(None),
    end_date: Optional[str] = Form(None),
    item_id: Optional[int] = Form(None),
    category_id: Optional[int] = Form(None),
    session: Session = Depends(get_session)
):
    try:
        # Parse dates
        start_dt = datetime.fromisoformat(start_date) if start_date else None
        end_dt = datetime.fromisoformat(end_date) if end_date else None
        
        # Validate scope-specific requirements
        if scope == m.DiscountScope.item and not item_id:
            raise HTTPException(status_code=400, detail="Item ID required for item-specific discounts")
        if scope == m.DiscountScope.category and not category_id:
            raise HTTPException(status_code=400, detail="Category ID required for category-specific discounts")
        
        discount = m.Discount(
            name=name,
            code=code,
            discount_type=discount_type,
            scope=scope,
            value=value,
            min_order_amount=min_order_amount,
            max_discount_amount=max_discount_amount,
            usage_limit=usage_limit,
            start_date=start_dt,
            end_date=end_dt,
            item_id=item_id if scope == m.DiscountScope.item else None,
            category_id=category_id if scope == m.DiscountScope.category else None,
            usage_count=0,
            active=True
        )
        
        session.add(discount)
        session.commit()
        return RedirectResponse(url="/admin", status_code=303)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/discount/{discount_id}/toggle")
def toggle_discount(discount_id: int, session: Session = Depends(get_session)):
    discount = session.get(m.Discount, discount_id)
    if not discount:
        raise HTTPException(status_code=404, detail="Discount not found")
    
    discount.active = not discount.active
    session.add(discount)
    session.commit()
    return RedirectResponse(url="/admin", status_code=303)
