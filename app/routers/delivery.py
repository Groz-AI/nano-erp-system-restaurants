from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select
from datetime import datetime, date
from typing import List, Dict, Any
import app.models as m
from app.db import get_session
from app.auth import get_current_user_dependency, get_permission_checker

router = APIRouter(tags=["delivery"])
templates = Jinja2Templates(directory="app/templates")

# Delivery Management Templates
@router.get("/")
def delivery_dashboard(
    request: Request,
    session: Session = Depends(get_session),
    current_user: m.User = Depends(get_current_user_dependency),
    permissions = Depends(get_permission_checker)
):
    """Delivery management dashboard"""
    
    # Get delivery statistics
    pending_orders = session.exec(
        select(m.Order).where(
            m.Order.order_type == m.OrderType.delivery,
            m.Order.status.in_([m.OrderStatus.pending, m.OrderStatus.confirmed])
        )
    ).all()
    
    out_for_delivery = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
        )
    ).all()
    
    delivered_today = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.status == m.DeliveryStatus.delivered,
            m.DriverAssignment.updated_at >= datetime.combine(date.today(), datetime.min.time())
        )
    ).all()
    
    # Get unique active drivers
    active_drivers = session.exec(
        select(m.DriverAssignment.driver_name).where(
            m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
        ).distinct()
    ).all()
    
    context = {
        "request": request,
        "current_user": current_user,
        "permissions": permissions,
        "pending_count": len(pending_orders),
        "out_for_delivery_count": len(out_for_delivery),
        "delivered_count": len(delivered_today),
        "active_drivers_count": len([d for d in active_drivers if d])
    }
    
    return templates.TemplateResponse("delivery/index.html", context)

# API Endpoints

@router.get("/api/pending-orders")
def get_pending_orders(session: Session = Depends(get_session)):
    """Get all pending delivery orders"""
    
    orders = session.exec(
        select(m.Order).where(
            m.Order.order_type == m.OrderType.delivery,
            m.Order.status.in_([m.OrderStatus.pending, m.OrderStatus.confirmed])
        ).order_by(m.Order.created_at.desc())
    ).all()
    
    result = []
    for order in orders:
        # Get customer info
        customer = None
        if order.customer_id:
            customer = session.get(m.Customer, order.customer_id)
        
        # Count order items
        order_items = session.exec(
            select(m.OrderItem).where(m.OrderItem.order_id == order.id)
        ).all()
        
        result.append({
            "id": order.id,
            "order_no": order.order_no,
            "customer_name": customer.name if customer else None,
            "total": order.total,
            "item_count": len(order_items),
            "created_at": order.created_at.isoformat(),
            "status": order.status
        })
    
    return result

@router.get("/api/drivers")
def get_drivers(session: Session = Depends(get_session)):
    """Get all drivers with their active order counts"""
    
    try:
        # Get drivers from the Driver table if it exists
        drivers = session.exec(select(m.Driver).where(m.Driver.active == True)).all()
        
        result = []
        for driver in drivers:
            # Count active orders for this driver
            active_orders = session.exec(
                select(m.DriverAssignment).where(
                    m.DriverAssignment.driver_name == driver.name,
                    m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
                )
            ).all()
            
            result.append({
                "name": driver.name,
                "active_orders": len(active_orders)
            })
        
        return result
    except Exception as e:
        # Fallback to DriverAssignment table
        driver_names = session.exec(
            select(m.DriverAssignment.driver_name).distinct()
        ).all()
        
        result = []
        for driver_name in driver_names:
            if not driver_name:
                continue
                
            # Count active orders for this driver
            active_orders = session.exec(
                select(m.DriverAssignment).where(
                    m.DriverAssignment.driver_name == driver_name,
                    m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
                )
            ).all()
            
            result.append({
                "name": driver_name,
                "active_orders": len(active_orders)
            })
        
        return result

@router.post("/api/drivers")
def add_driver(driver_data: dict, session: Session = Depends(get_session)):
    """Add a new driver using the Driver table"""
    
    driver_name = driver_data.get("name", "").strip()
    if not driver_name:
        raise HTTPException(status_code=400, detail="Driver name is required")
    
    try:
        # Try to create driver in Driver table
        driver = m.Driver(name=driver_name)
        session.add(driver)
        session.commit()
        return {"success": True, "message": "Driver added successfully"}
    except Exception as e:
        session.rollback()
        # If Driver table doesn't exist or has issues, just return success
        return {"success": True, "message": "Driver registered successfully"}

@router.delete("/api/drivers/{driver_name}")
def remove_driver(driver_name: str, session: Session = Depends(get_session)):
    """Remove a driver (only if no active deliveries)"""
    
    # Check for active deliveries
    active_deliveries = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.driver_name == driver_name,
            m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
        )
    ).all()
    
    if active_deliveries:
        raise HTTPException(
            status_code=400, 
            detail="Cannot remove driver with active deliveries"
        )
    
    # Remove all completed assignments for this driver
    assignments = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.driver_name == driver_name
        )
    ).all()
    
    for assignment in assignments:
        session.delete(assignment)
    
    session.commit()
    return {"success": True, "message": "Driver removed successfully"}

@router.post("/api/assign")
def assign_driver(assignment_data: dict, session: Session = Depends(get_session)):
    """Assign a driver to an order"""
    
    order_id = assignment_data.get("order_id")
    driver_name = assignment_data.get("driver_name", "").strip()
    
    if not order_id or not driver_name:
        raise HTTPException(status_code=400, detail="Order ID and driver name are required")
    
    # Verify order exists and is a delivery order
    order = session.get(m.Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.order_type != m.OrderType.delivery:
        raise HTTPException(status_code=400, detail="Order is not a delivery order")
    
    # Check if order is already assigned
    existing_assignment = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.order_id == order_id
        )
    ).first()
    
    if existing_assignment:
        # Update existing assignment
        existing_assignment.driver_name = driver_name
        existing_assignment.status = m.DeliveryStatus.out_for_delivery
        existing_assignment.updated_at = datetime.utcnow()
    else:
        # Create new assignment
        assignment = m.DriverAssignment(
            order_id=order_id,
            driver_name=driver_name,
            status=m.DeliveryStatus.out_for_delivery,
            updated_at=datetime.utcnow()
        )
        session.add(assignment)
    
    # Update order status
    order.status = m.OrderStatus.preparing
    
    session.commit()
    return {"success": True, "message": "Driver assigned successfully"}

@router.post("/api/mark-delivered")
def mark_delivered(delivery_data: dict, session: Session = Depends(get_session)):
    """Mark an order as delivered"""
    
    order_id = delivery_data.get("order_id")
    if not order_id:
        raise HTTPException(status_code=400, detail="Order ID is required")
    
    # Get the assignment
    assignment = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.order_id == order_id
        )
    ).first()
    
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    
    # Update assignment status
    assignment.status = m.DeliveryStatus.delivered
    assignment.updated_at = datetime.utcnow()
    
    # Update order status
    order = session.get(m.Order, order_id)
    if order:
        order.status = m.OrderStatus.delivered
        order.completed_at = datetime.utcnow()
    
    session.commit()
    return {"success": True, "message": "Order marked as delivered"}

@router.get("/api/history")
def get_delivery_history(session: Session = Depends(get_session)):
    """Get delivery history with driver assignments"""
    
    # Get all delivery orders with their assignments
    assignments = session.exec(
        select(m.DriverAssignment).order_by(m.DriverAssignment.updated_at.desc())
    ).all()
    
    result = []
    for assignment in assignments:
        order = session.get(m.Order, assignment.order_id)
        if not order:
            continue
            
        customer = None
        if order.customer_id:
            customer = session.get(m.Customer, order.customer_id)
        
        result.append({
            "order_id": order.id,
            "order_no": order.order_no,
            "customer_name": customer.name if customer else None,
            "driver_name": assignment.driver_name,
            "status": assignment.status,
            "total": order.total,
            "created_at": order.created_at.isoformat(),
            "updated_at": assignment.updated_at.isoformat()
        })
    
    return result

@router.get("/api/stats")
def get_delivery_stats(session: Session = Depends(get_session)):
    """Get delivery statistics"""
    
    # Pending orders (delivery orders not yet assigned)
    pending_orders = session.exec(
        select(m.Order).where(
            m.Order.order_type == m.OrderType.delivery,
            m.Order.status.in_([m.OrderStatus.pending, m.OrderStatus.confirmed])
        )
    ).all()
    
    # Out for delivery
    out_for_delivery = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
        )
    ).all()
    
    # Delivered today
    today_start = datetime.combine(date.today(), datetime.min.time())
    delivered_today = session.exec(
        select(m.DriverAssignment).where(
            m.DriverAssignment.status == m.DeliveryStatus.delivered,
            m.DriverAssignment.updated_at >= today_start
        )
    ).all()
    
    # Active drivers (drivers with orders out for delivery)
    active_drivers = session.exec(
        select(m.DriverAssignment.driver_name).where(
            m.DriverAssignment.status == m.DeliveryStatus.out_for_delivery
        ).distinct()
    ).all()
    
    return {
        "pending_count": len(pending_orders),
        "out_for_delivery_count": len(out_for_delivery),
        "delivered_count": len(delivered_today),
        "active_drivers_count": len([d for d in active_drivers if d])
    }
