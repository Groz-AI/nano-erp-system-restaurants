from __future__ import annotations

from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlmodel import Session, select, func
from app.db import get_session
from app import models as m
from app.templates import templates
# Import services directly from services.py to avoid package conflicts
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services import DeliveryService
from datetime import datetime, timedelta
from typing import Optional

router = APIRouter()


@router.get("/")
def crm_home(request: Request, session: Session = Depends(get_session)):
    # Get customers with enhanced shopping information
    customers_query = select(m.Customer).order_by(m.Customer.total_spent.desc())
    customers = session.exec(customers_query).all()
    
    # Get delivery assignments
    queued = session.exec(select(m.DriverAssignment).where(m.DriverAssignment.status == m.DeliveryStatus.queued)).all()
    out = session.exec(select(m.DriverAssignment).where(m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery)).all()
    delivered = session.exec(select(m.DriverAssignment).where(m.DriverAssignment.status == m.DeliveryStatus.delivered)).all()
    
    # Calculate customer analytics
    total_customers = len(customers)
    active_customers = len([c for c in customers if c.last_order_date and c.last_order_date > datetime.utcnow() - timedelta(days=30)])
    total_loyalty_points = sum(c.loyalty_points for c in customers)
    
    analytics = {
        "total_customers": total_customers,
        "active_customers": active_customers,
        "total_loyalty_points": total_loyalty_points,
        "avg_order_value": sum(c.total_spent for c in customers) / max(sum(c.total_orders for c in customers), 1)
    }
    
    return templates.TemplateResponse("crm/index.html", {
        "request": request, 
        "customers": customers, 
        "queued": queued, 
        "out": out, 
        "delivered": delivered,
        "analytics": analytics
    })


@router.post("/customer")
def add_customer(
    name: str = Form(...), 
    phone: str = Form(""), 
    email: str = Form(""),
    address: str = Form(""),
    preferred_payment_method: str = Form("cash"),
    notes: str = Form(""),
    session: Session = Depends(get_session)
):
    customer = m.Customer(
        name=name,
        phone=phone or None,
        email=email or None,
        address=address or None,
        preferred_payment_method=preferred_payment_method,
        notes=notes or None,
        total_orders=0,
        total_spent=0.0,
        loyalty_points=0
    )
    session.add(customer)
    session.commit()
    return RedirectResponse(url="/crm", status_code=303)


@router.get("/customer/{customer_id}")
def view_customer(customer_id: int, request: Request, session: Session = Depends(get_session)):
    customer = session.get(m.Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    
    # Get customer's order history
    orders = session.exec(
        select(m.Order).where(m.Order.customer_id == customer_id).order_by(m.Order.created_at.desc())
    ).all()
    
    # Calculate customer insights
    recent_orders = [o for o in orders if o.created_at and o.created_at > datetime.utcnow() - timedelta(days=30)]
    favorite_items = session.exec(
        select(m.Item.name, func.sum(m.OrderItem.qty).label('total_qty'))
        .select_from(m.OrderItem)
        .join(m.Order, m.OrderItem.order_id == m.Order.id)
        .join(m.Item, m.OrderItem.item_id == m.Item.id)
        .where(m.Order.customer_id == customer_id)
        .group_by(m.Item.name)
        .order_by(func.sum(m.OrderItem.qty).desc())
        .limit(5)
    ).all()
    
    insights = {
        "recent_orders_count": len(recent_orders),
        "recent_orders_value": sum(o.total for o in recent_orders),
        "favorite_items": favorite_items,
        "avg_order_value": customer.total_spent / max(customer.total_orders, 1),
        "loyalty_tier": "Gold" if customer.loyalty_points > 1000 else "Silver" if customer.loyalty_points > 500 else "Bronze"
    }
    
    return templates.TemplateResponse("crm/customer.html", {
        "request": request,
        "customer": customer,
        "orders": orders,
        "insights": insights
    })

@router.post("/customer/{customer_id}/update")
def update_customer(
    customer_id: int,
    name: str = Form(...),
    phone: str = Form(""),
    email: str = Form(""),
    address: str = Form(""),
    preferred_payment_method: str = Form("cash"),
    notes: str = Form(""),
    session: Session = Depends(get_session)
):
    customer = session.get(m.Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    
    customer.name = name
    customer.phone = phone or None
    customer.email = email or None
    customer.address = address or None
    customer.preferred_payment_method = preferred_payment_method
    customer.notes = notes or None
    
    session.add(customer)
    session.commit()
    return RedirectResponse(url=f"/crm/customer/{customer_id}", status_code=303)

@router.post("/assign_driver")
async def assign_driver(order_id: int = Form(...), driver_name: str = Form("Driver"), session: Session = Depends(get_session)):
    try:
        assignment = DeliveryService.assign_delivery_staff(session, order_id, driver_name)
        return RedirectResponse(url="/crm", status_code=303)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/advance_status")
async def advance_status(assignment_id: int = Form(...), session: Session = Depends(get_session)):
    assignment = session.get(m.DriverAssignment, assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    try:
        new_status = None
        if assignment.status == m.DeliveryStatus.queued:
            new_status = m.DeliveryStatus.out_for_delivery
        elif assignment.status == m.DeliveryStatus.out_for_delivery:
            new_status = m.DeliveryStatus.delivered
        
        if new_status:
            DeliveryService.update_delivery_status(session, assignment.order_id, new_status)
        
        return RedirectResponse(url="/crm", status_code=303)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/customers")
def get_customers_api(session: Session = Depends(get_session)):
    """API endpoint to get customers for POS selection"""
    customers = session.exec(select(m.Customer).order_by(m.Customer.name)).all()
    return [{"id": c.id, "name": c.name, "phone": c.phone} for c in customers]


@router.post("/api/customer")
def create_customer_api(
    customer_data: dict,
    session: Session = Depends(get_session)
):
    """API endpoint to create a new customer from POS"""
    try:
        customer = m.Customer(
            name=customer_data["name"],
            phone=customer_data.get("phone"),
            email=customer_data.get("email"),
            address=customer_data.get("address"),
            preferred_payment_method=customer_data.get("preferred_payment_method", "cash"),
            notes=customer_data.get("notes", ""),
            total_orders=0,
            total_spent=0.0,
            loyalty_points=0
        )
        session.add(customer)
        session.commit()
        session.refresh(customer)
        
        return {
            "id": customer.id,
            "name": customer.name,
            "phone": customer.phone,
            "email": customer.email,
            "address": customer.address,
            "preferred_payment_method": customer.preferred_payment_method
        }
    except Exception as e:
        session.rollback()
        raise HTTPException(status_code=400, detail=f"Failed to create customer: {str(e)}")
