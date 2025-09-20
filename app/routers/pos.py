from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response, HTMLResponse
from sqlmodel import Session, select
from pydantic import BaseModel
import uuid

from app.db import get_session
from app import models as m
# Import services directly from services.py to avoid package conflicts
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from services import OrderService, DiscountService, FinanceIntegrationService, ReceiptService
# FinanceService temporarily disabled to fix imports
FinanceService = None
from app.websockets import emit_order_event, emit_payment_event
from app.templates import templates


router = APIRouter()


@router.get("/")
def pos_home(request: Request, session: Session = Depends(get_session)):
    """POS main page"""
    items = session.exec(select(m.Item).where(m.Item.is_menu_item == True).where(m.Item.active == True)).all()
    categories = session.exec(select(m.Category).where(m.Category.is_active == True)).all()
    
    # Get current shift
    shift = session.exec(select(m.Shift).where(m.Shift.closed_at.is_(None))).first()
    
    return templates.TemplateResponse("pos/index.html", {
        "request": request, 
        "items": items, 
        "categories": categories,
        "shift": shift
    })


@router.get("/orders")
def pos_orders(request: Request, session: Session = Depends(get_session)):
    """POS orders page"""
    # Get all orders with their items
    orders = session.exec(
        select(m.Order)
        .order_by(m.Order.created_at.desc())
    ).all()
    
    return templates.TemplateResponse("pos/orders.html", {
        "request": request,
        "orders": orders
    })


@router.post("/shift/open")
def open_shift(opening_float: float = Form(0.0), user_id: int = Form(1), session: Session = Depends(get_session)):
    open_shift = m.Shift(user_id=user_id, opening_float=opening_float)
    session.add(open_shift)
    session.commit()
    return RedirectResponse(url="/pos", status_code=303)


@router.post("/shift/close")
def close_shift(closing_cash: float = Form(0.0), session: Session = Depends(get_session)):
    shift = session.exec(select(m.Shift).where(m.Shift.closed_at == None).order_by(m.Shift.id.desc())).first()
    if not shift:
        raise HTTPException(status_code=400, detail="No open shift")
    shift.closed_at = datetime.utcnow()
    shift.closing_cash = closing_cash
    session.add(shift)
    session.commit()
    return RedirectResponse(url="/pos", status_code=303)


# Pydantic models for API
class CartItem(BaseModel):
    item_id: int
    qty: int

class OrderCreateRequest(BaseModel):
    items: List[CartItem]
    order_type: m.OrderType = m.OrderType.dine_in
    payment_method: str = "CASH"
    notes: Optional[str] = None

class OrderLineResponse(BaseModel):
    item_id: int
    name: str
    qty: int
    unit_price: float
    line_total: float

class OrderCreateResponse(BaseModel):
    order_no: str
    sub_total: float
    tax_total: float
    grand_total: float
    lines: List[OrderLineResponse]

# API endpoints
@router.get("/api/categories")
def get_categories(session: Session = Depends(get_session)):
    """Get all active categories for POS"""
    categories = session.exec(select(m.Category).where(m.Category.is_active == True)).all()
    return {
        "categories": [
            {
                "id": c.id, 
                "name_en": c.name_en, 
                "name_ar": c.name_ar,
                "code": c.name_en.upper().replace(" ", "_")
            } for c in categories
        ]
    }

@router.get("/api/items")
def get_items_by_category(category_id: int, session: Session = Depends(get_session)):
    """Get items by category for POS"""
    items = session.exec(
        select(m.Item)
        .where(m.Item.category_id == category_id)
        .where(m.Item.is_menu_item == 1)
        .where(m.Item.active == 1)
    ).all()
    return [{"id": i.id, "name": i.name, "sku": i.sku, "price": float(i.price), "uom": "EA"} for i in items]

@router.post("/api/create_order")
def create_order_api(order_data: dict, session: Session = Depends(get_session)):
    """Create order via API with proper validation and finance integration"""
    
    try:
        # Extract data from request
        items = order_data.get("items", [])
        order_type = order_data.get("order_type", "dine_in")
        customer_id = order_data.get("customer_id")
        payment_method = order_data.get("payment_method", "cash")
        driver_name = order_data.get("driver_name")
        table_number = order_data.get("table_number")
        notes = order_data.get("notes")
        
        print(f"Creating order with data: {order_data}")
        print(f"Items count: {len(items)}")
        print(f"Order type: {order_type}")
        print(f"Payment method: {payment_method}")
        
        # Validate items not empty
        if not items:
            raise HTTPException(status_code=422, detail="items must not be empty")
        
        # Validate all quantities > 0
        for item in items:
            if item.get("qty", 0) <= 0:
                raise HTTPException(status_code=422, detail="All item quantities must be greater than 0")
        
        # Calculate totals
        order_items_data = []
        subtotal = 0.0
        
        for cart_item in items:
            item = session.get(m.Item, cart_item["item_id"])
            if not item:
                raise HTTPException(status_code=404, detail=f"Item {cart_item['item_id']} not found")
            
            line_total = float(item.price) * cart_item["qty"]
            order_items_data.append({
                "item_id": item.id,
                "name": item.name,
                "qty": cart_item["qty"],
                "unit_price": float(item.price),
                "line_total": line_total
            })
            subtotal += line_total
        
        # Calculate tax (15%)
        tax_rate = 0.15
        tax_total = subtotal * tax_rate
        grand_total = subtotal + tax_total
        
        # Generate order number
        order_no = f"POS-{datetime.now().strftime('%Y-%m-%d')}-{uuid.uuid4().hex[:6].upper()}"
        
        # Convert order_type string to enum
        if isinstance(order_type, str):
            order_type = m.OrderType(order_type)
        
        # Create order
        order = m.Order(
            order_no=order_no,
            order_type=order_type,
            customer_id=customer_id,
            table_number=table_number,
            payment_method=payment_method,
            driver_name=driver_name,
            subtotal=subtotal,
            sub_total=subtotal,
            tax=tax_total,
            tax_total=tax_total,
            total=grand_total,
            grand_total=grand_total,
            notes=notes,
            status=m.OrderStatus.pending
        )
        session.add(order)
        session.flush()  # Get order ID
        
        # Create driver assignment if driver is specified and order is delivery
        if driver_name and order_type == m.OrderType.delivery:
            driver_assignment = m.DriverAssignment(
                order_id=order.id,
                driver_name=driver_name,
                status=m.DeliveryStatus.out_for_delivery,
                updated_at=datetime.utcnow()
            )
            session.add(driver_assignment)
        
        # Create order items with inventory deduction
        response_lines = []
        for item_data in order_items_data:
            # Create order item
            order_item = m.OrderItem(
                order_id=order.id,
                item_id=item_data["item_id"],
                qty=item_data["qty"],
                price=item_data["unit_price"]
            )
            session.add(order_item)
            
            # Deduct inventory
            stock_movement = m.StockMovement(
                item_id=item_data["item_id"],
                qty=-item_data["qty"],  # Negative for outbound
                movement_type=m.StockMovementType.sale,
                reference=f"order:{order.id}"
            )
            session.add(stock_movement)
            
            response_lines.append({
                "item_id": item_data["item_id"],
                "name": item_data["name"],
                "qty": item_data["qty"],
                "unit_price": item_data["unit_price"],
                "line_total": item_data["line_total"]
            })
        
        session.commit()
        
        # Mark order as paid and create finance transaction if payment method provided
        if payment_method:
            order.status = m.OrderStatus.paid
            session.add(order)
            session.commit()
            
            # Create finance transaction
            try:
                from app.services import FinanceIntegrationService
                FinanceIntegrationService.create_order_transaction(session, order)
            except Exception as finance_error:
                print(f"Warning: Failed to create finance transaction: {finance_error}")
                # Continue without failing the order creation
        
        return {
            "success": True,
            "order_id": order.id,
            "order_no": order_no,
            "sub_total": subtotal,
            "tax_total": tax_total,
            "grand_total": grand_total,
            "lines": response_lines
        }
        
    except Exception as e:
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to create order: {str(e)}")


def generate_receipt_content(session: Session, order: m.Order) -> str:
    """Generate HTML content for receipt"""
    # Get order lines (using OrderItem model)
    order_lines = session.exec(
        select(m.OrderItem).where(m.OrderItem.order_id == order.id)
    ).all()
    
    # Create simple HTML receipt
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Receipt #{order.order_no}</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            .header {{ text-align: center; margin-bottom: 20px; }}
            .order-info {{ margin-bottom: 20px; }}
            table {{ width: 100%; border-collapse: collapse; }}
            th, td {{ padding: 8px; text-align: left; border-bottom: 1px solid #ddd; }}
            .total {{ font-weight: bold; }}
            .print-btn {{ margin: 20px 0; text-align: center; }}
            .print-btn button {{ padding: 10px 20px; font-size: 16px; cursor: pointer; }}
            @media print {{ .print-btn {{ display: none; }} }}
        </style>
        <script>
            function printReceipt() {{
                window.print();
            }}
        </script>
    </head>
    <body>
        <div class="header">
            <h2>🍽️ Restaurant ERP</h2>
            <h3>Receipt #{order.order_no}</h3>
        </div>
        <div class="order-info">
            <p><strong>Date:</strong> {order.created_at.strftime('%Y-%m-%d %H:%M')}</p>
            <p><strong>Order Type:</strong> {order.order_type.value.replace('_', ' ').title()}</p>
            <p><strong>Payment Method:</strong> {order.payment_method or 'Cash'}</p>
            {f'<p><strong>Table:</strong> {order.table_number}</p>' if order.table_number else ''}
        </div>
        <table>
            <thead>
                <tr>
                    <th>Item</th>
                    <th>Qty</th>
                    <th>Price</th>
                    <th>Total</th>
                </tr>
            </thead>
            <tbody>
    """
    
    for line in order_lines:
        # Get item name from the item table
        item = session.get(m.Item, line.item_id)
        item_name = item.name if item else f"Item {line.item_id}"
        line_total = line.qty * line.price
        
        html_content += f"""
                <tr>
                    <td>{item_name}</td>
                    <td>{line.qty}</td>
                    <td>${line.price:.2f}</td>
                    <td>${line_total:.2f}</td>
                </tr>
        """
    
    html_content += f"""
            </tbody>
        </table>
        <div style="margin-top: 20px; text-align: right;">
            <p><strong>Subtotal: ${order.sub_total:.2f}</strong></p>
            <p><strong>Tax: ${order.tax_total:.2f}</strong></p>
            <p class="total"><strong>Total: ${order.grand_total:.2f}</strong></p>
        </div>
        <div class="print-btn">
            <button onclick="printReceipt()">🖨️ Print Receipt</button>
        </div>
        <div style="text-align: center; margin-top: 30px;">
            <p>Thank you for your business!</p>
            <p>Visit us again soon!</p>
        </div>
    </body>
    </html>
    """
    return html_content


@router.get("/api/receipt/{order_id}")
def generate_receipt_pdf(order_id: int, session: Session = Depends(get_session)):
    """Generate HTML receipt for an order"""
    try:
        # Get order details
        order = session.get(m.Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        
        # Generate receipt content
        html_content = generate_receipt_content(session, order)
        
        # Save receipt to history if not already saved
        existing_receipt = session.exec(
            select(m.ReceiptHistory).where(m.ReceiptHistory.order_id == order_id)
        ).first()
        
        if not existing_receipt:
            try:
                # Get invoice for this order
                invoice = session.exec(
                    select(m.Invoice).where(m.Invoice.order_id == order_id)
                ).first()
                
                receipt_record = m.ReceiptHistory(
                    order_id=order_id,
                    invoice_id=invoice.id if invoice else None,
                    receipt_number=f"RCP-{order.order_no}",
                    receipt_content=html_content,
                    generated_at=datetime.utcnow()
                )
                session.add(receipt_record)
                session.commit()
                print(f"✅ Receipt saved to history: {receipt_record.receipt_number}")
            except Exception as receipt_save_error:
                print(f"❌ Warning: Failed to save receipt to history: {receipt_save_error}")
                import traceback
                traceback.print_exc()
        
        
        return HTMLResponse(
            content=html_content,
            status_code=200
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate receipt: {str(e)}")


# Add receipt history API endpoints
@router.get("/receipts")
def receipt_history(
    request: Request,
    session: Session = Depends(get_session)
):
    """Display receipt history page"""
    receipts = session.exec(
        select(m.ReceiptHistory)
        .order_by(m.ReceiptHistory.generated_at.desc())
        .limit(50)
    ).all()
    
    receipt_list = []
    for receipt in receipts:
        order = session.get(m.Order, receipt.order_id)
        receipt_list.append({
            "id": receipt.id,
            "receipt_number": receipt.receipt_number,
            "order_no": order.order_no if order else "N/A",
            "order_total": order.grand_total if order else 0.0,
            "generated_at": receipt.generated_at,
            "print_count": receipt.print_count,
            "last_printed_at": receipt.last_printed_at
        })
    
    return templates.TemplateResponse("pos/receipt_history.html", {
        "request": request,
        "receipts": receipt_list
    })

@router.get("/api/receipt/history/{receipt_id}")
def view_saved_receipt(receipt_id: int, session: Session = Depends(get_session)):
    """View a saved receipt from history"""
    receipt = session.get(m.ReceiptHistory, receipt_id)
    if not receipt:
        raise HTTPException(status_code=404, detail="Receipt not found")
    
    # Update print count
    receipt.print_count += 1
    receipt.last_printed_at = datetime.utcnow()
    session.add(receipt)
    session.commit()
    
    return HTMLResponse(
        content=receipt.receipt_content,
        status_code=200
    )

@router.get("/api/receipt/{order_id}/print")
def print_receipt_pdf(order_id: int, session: Session = Depends(get_session)):
    """Generate receipt for printing (inline display)"""
    try:
        # Get order details
        order = session.get(m.Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        
        # Get order lines (using OrderItem model)
        order_lines = session.exec(
            select(m.OrderItem).where(m.OrderItem.order_id == order_id)
        ).all()
        
        # Create printable HTML receipt
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Print Receipt #{order.order_no}</title>
            <style>
                @media print {{
                    body {{ margin: 0; }}
                    .no-print {{ display: none; }}
                }}
                body {{ font-family: Arial, sans-serif; margin: 20px; font-size: 14px; }}
                .header {{ text-align: center; margin-bottom: 20px; }}
                .order-info {{ margin-bottom: 20px; }}
                table {{ width: 100%; border-collapse: collapse; }}
                th, td {{ padding: 8px; text-align: left; border-bottom: 1px solid #ddd; }}
                .total {{ font-weight: bold; }}
                .print-button {{ margin: 20px 0; text-align: center; }}
                button {{ padding: 10px 20px; font-size: 16px; cursor: pointer; }}
            </style>
            <script>
                function printReceipt() {{
                    window.print();
                }}
                window.onload = function() {{
                    // Auto-print when page loads
                    setTimeout(printReceipt, 500);
                }}
            </script>
        </head>
        <body>
            <div class="print-button no-print">
                <button onclick="printReceipt()">🖨️ Print Receipt</button>
            </div>
            <div class="header">
                <h2>Restaurant ERP</h2>
                <h3>Receipt #{order.order_no}</h3>
            </div>
            <div class="order-info">
                <p><strong>Date:</strong> {order.created_at.strftime('%Y-%m-%d %H:%M')}</p>
                <p><strong>Order Type:</strong> {order.order_type}</p>
                <p><strong>Payment Method:</strong> {order.payment_method}</p>
                {f'<p><strong>Table:</strong> {order.table_number}</p>' if order.table_number else ''}
            </div>
            <table>
                <thead>
                    <tr>
                        <th>Item</th>
                        <th>Qty</th>
                        <th>Price</th>
                        <th>Total</th>
                    </tr>
                </thead>
                <tbody>
        """
        
        for line in order_lines:
            # Get item name from the item table
            item = session.get(m.Item, line.item_id)
            item_name = item.name if item else f"Item {line.item_id}"
            line_total = line.qty * line.price
            
            html_content += f"""
                    <tr>
                        <td>{item_name}</td>
                        <td>{line.qty}</td>
                        <td>${line.price:.2f}</td>
                        <td>${line_total:.2f}</td>
                    </tr>
            """
        
        html_content += f"""
                </tbody>
            </table>
            <div style="margin-top: 20px; text-align: right;">
                <p><strong>Subtotal: ${order.sub_total:.2f}</strong></p>
                <p><strong>Tax: ${order.tax_total:.2f}</strong></p>
                <p class="total"><strong>Total: ${order.grand_total:.2f}</strong></p>
            </div>
            <div style="text-align: center; margin-top: 30px;">
                <p>Thank you for your business!</p>
            </div>
        </body>
        </html>
        """
        
        return Response(
            content=html_content,
            media_type="text/html"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate receipt: {str(e)}")

@router.post("/create_order")
async def create_order(
    order_type: m.OrderType = Form(m.OrderType.dine_in),
    customer_id: Optional[str] = Form(None),
    service_rate: Optional[str] = Form(None),
    tax_rate: Optional[str] = Form(None),
    discount_code: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    session: Session = Depends(get_session),
    request: Request = None,
):
    form = await request.form()
    # Collect items by reading all form fields like qty_<item_id>
    items = session.exec(select(m.Item).where(m.Item.is_menu_item == True, m.Item.active == True)).all()
    order_items_data = []
    subtotal = 0.0
    
    for it in items:
        qty_str = form.get(f"qty_{it.id}")
        try:
            qty = float(qty_str) if qty_str else 0.0
        except ValueError:
            qty = 0.0
        if qty > 0:
            order_items_data.append({
                "item_id": it.id,
                "qty": qty,
                "price": it.price
            })
            subtotal += it.price * qty

    if not order_items_data:
        raise HTTPException(status_code=400, detail="No items selected")

    # Calculate discounts
    discount_result = DiscountService.calculate_discount(session, order_items_data, discount_code)
    discount_amount = discount_result["total_discount"]
    
    # Use settings or provided override
    tax_setting = session.exec(select(m.TaxSetting)).first() or m.TaxSetting(rate=0.15)
    service_setting = session.exec(select(m.ServiceChargeSetting)).first() or m.ServiceChargeSetting(rate=0.1)

    # Parse optional percentage inputs safely
    def parse_rate(val: Optional[str], default_rate: float) -> float:
        if not val:
            return default_rate
        try:
            num = float(val)
        except ValueError:
            return default_rate
        return num / 100.0 if num >= 1 else num

    s_rate = parse_rate(service_rate, service_setting.rate)
    t_rate = parse_rate(tax_rate, tax_setting.rate)

    service = round(subtotal * s_rate, 2)
    tax = round((subtotal + service - discount_amount) * t_rate, 2)
    total = round(subtotal + service + tax - discount_amount, 2)

    # Get discount ID if applied
    discount_id = None
    if discount_result["applied_discounts"]:
        discount_id = discount_result["applied_discounts"][0]["id"]

    # Parse customer_id safely
    parsed_customer_id = None
    if customer_id and customer_id.strip():
        try:
            parsed_customer_id = int(customer_id)
        except ValueError:
            parsed_customer_id = None

    # Create order with enhanced data
    order_data = {
        "order_type": order_type,
        "customer_id": parsed_customer_id,
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "discount_id": discount_id,
        "service_charge": service,
        "tax": tax,
        "total": total,
        "notes": notes,
        "status": m.OrderStatus.pending
    }
    
    order = OrderService.create_order_with_finance(session, order_data)

    # Create order items with category snapshots
    for item_data in order_items_data:
        item = session.get(m.Item, item_data["item_id"])
        category = session.get(m.Category, item.category_id) if item and item.category_id else None
        
        order_item = m.OrderItem(
            order_id=order.id,
            item_id=item_data["item_id"],
            qty=item_data["qty"],
            price=item_data["price"],
            # Category snapshot for consistent reporting
            category_id=item.category_id if item else None,
            category_name_en=category.name_en if category else None,
            category_name_ar=category.name_ar if category else None
        )
        session.add(order_item)
    session.commit()

    # Reduce stock for recipe ingredients
    for item_data in order_items_data:
        recipe = session.exec(select(m.Recipe).where(m.Recipe.menu_item_id == item_data["item_id"])).first()
        if recipe:
            ings = session.exec(select(m.RecipeIngredient).where(m.RecipeIngredient.recipe_id == recipe.id)).all()
            for ig in ings:
                session.add(m.StockMovement(
                    item_id=ig.ingredient_item_id,
                    qty=-ig.qty * item_data["qty"],
                    movement_type=m.StockMovementType.sale,
                    reference=f"order:{order.id}"
                ))
    session.commit()

    # Emit real-time event
    customer_name = None
    if customer_id:
        customer = session.get(m.Customer, customer_id)
        customer_name = customer.name if customer else None
    
    await emit_order_event(order.id, customer_name, total)

    return RedirectResponse(url=f"/pos/order/{order.id}", status_code=303)


@router.get("/order/{order_id}")
def view_order(order_id: int, request: Request, session: Session = Depends(get_session)):
    order = session.get(m.Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    items = session.exec(select(m.OrderItem, m.Item).where(m.OrderItem.order_id == order_id, m.OrderItem.item_id == m.Item.id)).all()
    payments = session.exec(select(m.Payment).where(m.Payment.order_id == order_id)).all()
    paid = sum(p.amount for p in payments)
    due = max(0.0, order.total - paid)
    return templates.TemplateResponse("pos/order.html", {"request": request, "order": order, "items": items, "payments": payments, "paid": paid, "due": due})


@router.post("/pay")
async def pay_order(order_id: int = Form(...), amount: float = Form(...), method: m.PaymentMethod = Form(...), session: Session = Depends(get_session)):
    order = session.get(m.Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    payment = m.Payment(order_id=order_id, amount=amount, method=method)
    session.add(payment)
    session.commit()
    
    # Check if order is fully paid and update status
    payments = session.exec(select(m.Payment).where(m.Payment.order_id == order_id)).all()
    total_paid = sum(p.amount for p in payments)
    
    if total_paid >= order.total:
        # Update order status to paid and create finance transaction
        OrderService.update_order_status(session, order_id, m.OrderStatus.paid)
        
        # Emit payment event
        await emit_payment_event(order_id, amount, method.value)
    
    return RedirectResponse(url=f"/pos/order/{order_id}", status_code=303)


@router.post("/order/{order_id}/status")
async def update_order_status_endpoint(order_id: int, request: Request, session: Session = Depends(get_session)):
    """API endpoint to update order status"""
    try:
        data = await request.json()
        new_status = m.OrderStatus(data["status"])
        
        updated_order = OrderService.update_order_status(session, order_id, new_status)
        return {"success": True, "status": updated_order.status.value}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
