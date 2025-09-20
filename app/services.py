"""
Business logic services for the Restaurant ERP system
Handles complex operations and integrations between modules
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlmodel import Session, select
from app import models as m
from app.validators import ValidationError, BusinessRuleValidator
import logging

logger = logging.getLogger(__name__)


class FinanceIntegrationService:
    """Service to handle automatic finance transaction creation for orders"""
    
    @staticmethod
    def create_order_transaction(session: Session, order: m.Order) -> m.Transaction:
        """Create a finance transaction when an order is created/paid"""
        try:
            # Get or create revenue account
            revenue_account = session.exec(
                select(m.Account).where(
                    m.Account.account_type == m.AccountType.revenue
                )
            ).first()
            
            if not revenue_account:
                revenue_account = m.Account(
                    name="Sales Revenue",
                    account_type=m.AccountType.revenue,
                    balance=0.0
                )
                session.add(revenue_account)
                session.commit()
                session.refresh(revenue_account)
            
            # Create transaction
            transaction = m.Transaction(
                account_id=revenue_account.id,
                transaction_type=m.TransactionType.sale,
                amount=order.grand_total,
                description=f"Order #{order.order_no} - {order.order_type.value}",
                reference=str(order.id)
            )
            
            session.add(transaction)
            session.commit()
            session.refresh(transaction)
            
            # Update account balance
            revenue_account.balance += order.grand_total
            session.add(revenue_account)
            
            # Create invoice record for the order
            invoice = m.Invoice(
                invoice_no=f"INV-{order.order_no}",
                customer_id=order.customer_id,
                order_id=order.id,
                amount=order.sub_total,
                tax_amount=order.tax_total,
                total_amount=order.grand_total,
                status=m.InvoiceStatus.paid,
                due_date=order.created_at,
                paid_at=order.created_at,
                notes=f"Auto-generated invoice for order #{order.order_no}"
            )
            session.add(invoice)
            session.commit()
            session.refresh(invoice)
            
            # Create payment record
            payment_record = m.PaymentRecord(
                invoice_id=invoice.id,
                method=m.PaymentMethod.cash if order.payment_method == "cash" else m.PaymentMethod.card,
                amount=order.grand_total,
                reference=f"Order-{order.id}",
                notes=f"Payment for order #{order.order_no}"
            )
            session.add(payment_record)
            
            # Link transaction to order
            order.finance_transaction_id = transaction.id
            session.add(order)
            session.commit()
            
            # Generate and save receipt immediately
            try:
                from app.routers.pos import generate_receipt_content
                receipt_content = generate_receipt_content(session, order)
                
                receipt_record = m.ReceiptHistory(
                    order_id=order.id,
                    invoice_id=invoice.id,
                    receipt_number=f"RCP-{order.order_no}",
                    receipt_content=receipt_content,
                    generated_at=datetime.utcnow()
                )
                session.add(receipt_record)
                session.commit()
                logger.info(f"Created receipt record for order {order.id}")
            except Exception as receipt_error:
                logger.warning(f"Failed to create receipt record: {receipt_error}")
            
            logger.info(f"Created finance transaction {transaction.id} and invoice {invoice.id} for order {order.id}")
            return transaction
            
        except Exception as e:
            logger.error(f"Failed to create order transaction: {e}")
            session.rollback()
            raise ValidationError(f"Failed to create finance transaction: {str(e)}")
    
    @staticmethod
    def handle_order_refund(session: Session, order: m.Order, refund_amount: float) -> m.Transaction:
        """Handle refund transaction for an order"""
        try:
            revenue_account = session.exec(
                select(m.Account).where(
                    m.Account.account_type == m.AccountType.revenue
                )
            ).first()
            
            if not revenue_account:
                raise ValidationError("Revenue account not found")
            
            # Create refund transaction
            refund_transaction = m.Transaction(
                account_id=revenue_account.id,
                transaction_type=m.TransactionType.refund,
                amount=-refund_amount,  # Negative amount for refund
                description=f"Refund for Order #{order.id}",
                reference=str(order.id)
            )
            
            session.add(refund_transaction)
            
            # Update account balance
            revenue_account.balance -= refund_amount
            session.add(revenue_account)
            
            # Update order status
            order.status = m.OrderStatus.refunded
            session.add(order)
            
            session.commit()
            session.refresh(refund_transaction)
            
            logger.info(f"Created refund transaction {refund_transaction.id} for order {order.id}")
            return refund_transaction
            
        except Exception as e:
            logger.error(f"Failed to create refund transaction: {e}")
            session.rollback()
            raise ValidationError(f"Failed to process refund: {str(e)}")


class DiscountService:
    """Service to handle discount calculations and applications"""
    
    @staticmethod
    def calculate_discount(session: Session, order_items: List[Dict], discount_code: Optional[str] = None) -> Dict[str, Any]:
        """Calculate applicable discounts for an order"""
        try:
            total_discount = 0.0
            applied_discounts = []
            
            if discount_code:
                discount = session.exec(
                    select(m.Discount).where(
                        m.Discount.code == discount_code,
                        m.Discount.active == True
                    )
                ).first()
                
                if discount:
                    discount_amount = DiscountService._calculate_single_discount(
                        session, discount, order_items
                    )
                    if discount_amount > 0:
                        total_discount += discount_amount
                        applied_discounts.append({
                            "id": discount.id,
                            "name": discount.name,
                            "amount": discount_amount
                        })
                        
                        # Update usage count
                        discount.usage_count += 1
                        session.add(discount)
            
            return {
                "total_discount": total_discount,
                "applied_discounts": applied_discounts
            }
            
        except Exception as e:
            logger.error(f"Failed to calculate discount: {e}")
            return {"total_discount": 0.0, "applied_discounts": []}
    
    @staticmethod
    def _calculate_single_discount(session: Session, discount: m.Discount, order_items: List[Dict]) -> float:
        """Calculate discount amount for a single discount rule"""
        try:
            order_total = sum(item["price"] * item["qty"] for item in order_items)
            
            # Check minimum order amount
            if order_total < discount.min_order_amount:
                return 0.0
            
            # Check usage limit
            if discount.usage_limit and discount.usage_count >= discount.usage_limit:
                return 0.0
            
            # Check date validity
            now = datetime.utcnow()
            if discount.start_date and now < discount.start_date:
                return 0.0
            if discount.end_date and now > discount.end_date:
                return 0.0
            
            discount_amount = 0.0
            
            if discount.scope == m.DiscountScope.order:
                if discount.discount_type == m.DiscountType.percentage:
                    discount_amount = order_total * (discount.value / 100)
                elif discount.discount_type == m.DiscountType.fixed_amount:
                    discount_amount = discount.value
            
            elif discount.scope == m.DiscountScope.item and discount.item_id:
                for item in order_items:
                    if item["item_id"] == discount.item_id:
                        item_total = item["price"] * item["qty"]
                        if discount.discount_type == m.DiscountType.percentage:
                            discount_amount += item_total * (discount.value / 100)
                        elif discount.discount_type == m.DiscountType.fixed_amount:
                            discount_amount += discount.value * item["qty"]
            
            elif discount.scope == m.DiscountScope.category and discount.category_id:
                for item in order_items:
                    db_item = session.get(m.Item, item["item_id"])
                    if db_item and db_item.category_id == discount.category_id:
                        item_total = item["price"] * item["qty"]
                        if discount.discount_type == m.DiscountType.percentage:
                            discount_amount += item_total * (discount.value / 100)
                        elif discount.discount_type == m.DiscountType.fixed_amount:
                            discount_amount += discount.value * item["qty"]
            
            # Apply maximum discount limit
            if discount.max_discount_amount:
                discount_amount = min(discount_amount, discount.max_discount_amount)
            
            return round(discount_amount, 2)
            
        except Exception as e:
            logger.error(f"Failed to calculate single discount: {e}")
            return 0.0


class CustomerService:
    """Service to handle customer-related operations"""
    
    @staticmethod
    def update_customer_stats(session: Session, customer_id: int, order_total: float):
        """Update customer statistics after an order"""
        try:
            customer = session.get(m.Customer, customer_id)
            if customer:
                customer.total_orders += 1
                customer.total_spent += order_total
                customer.last_order_date = datetime.utcnow()
                
                # Award loyalty points (1 point per dollar spent)
                customer.loyalty_points += int(order_total)
                
                session.add(customer)
                session.commit()
                
                logger.info(f"Updated customer {customer_id} stats: orders={customer.total_orders}, spent=${customer.total_spent}")
                
        except Exception as e:
            logger.error(f"Failed to update customer stats: {e}")


# Receipt generation service
import io
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

class ReceiptService:
    """Service for generating PDF receipts"""
    
    @staticmethod
    def generate_receipt_pdf(session, order_id: int) -> bytes:
        """Generate PDF receipt for an order"""
        
        # Get order with items
        order = session.get(m.Order, order_id)
        if not order:
            raise ValueError(f"Order {order_id} not found")
        
        # Get order items
        order_items = session.exec(select(m.OrderItem).where(m.OrderItem.order_id == order_id)).all()
        
        # Get customer if exists
        customer = None
        if order.customer_id:
            customer = session.get(m.Customer, order.customer_id)
        
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, 
                              rightMargin=72, leftMargin=72,
                              topMargin=72, bottomMargin=18)
        
        # Container for the 'Flowable' objects
        story = []
        
        # Define styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue
        )
        
        header_style = ParagraphStyle(
            'CustomHeader',
            parent=styles['Normal'],
            fontSize=12,
            alignment=TA_CENTER,
            spaceAfter=20
        )
        
        normal_style = ParagraphStyle(
            'CustomNormal',
            parent=styles['Normal'],
            fontSize=10,
            spaceAfter=6
        )
        
        # Restaurant header
        story.append(Paragraph("🍽️ Restaurant ERP System", title_style))
        story.append(Paragraph("123 Main Street, City, Country", header_style))
        story.append(Paragraph("Phone: +1 234 567 8900 | Email: info@restaurant.com", header_style))
        story.append(Spacer(1, 20))
        
        # Receipt title
        story.append(Paragraph(f"<b>RECEIPT #{order.order_no}</b>", title_style))
        story.append(Spacer(1, 12))
        
        # Order info
        info_style = getSampleStyleSheet()['Normal']
        story.append(Paragraph(f"<b>Order #:</b> {order.order_no}", info_style))
        story.append(Paragraph(f"<b>Date:</b> {order.created_at.strftime('%Y-%m-%d %H:%M')}", info_style))
        story.append(Paragraph(f"<b>Type:</b> {order.order_type.value.replace('_', ' ').title()}", info_style))
        
        if customer:
            story.append(Paragraph(f"<b>Customer:</b> {customer.name}", info_style))
            if customer.phone:
                story.append(Paragraph(f"<b>Phone:</b> {customer.phone}", info_style))
        
        # Add driver info for delivery orders
        if order.order_type == m.OrderType.delivery:
            driver_assignment = session.exec(
                select(m.DriverAssignment).where(m.DriverAssignment.order_id == order.id)
            ).first()
            if driver_assignment and driver_assignment.driver_name:
                story.append(Paragraph(f"<b>Driver:</b> {driver_assignment.driver_name}", info_style))
        
        story.append(Spacer(1, 20))
        
        # Items table
        table_data = [['Item', 'Qty', 'Price', 'Total']]
        
        for order_item in order_items:
            item = session.get(m.Item, order_item.item_id)
            item_name = item.name if item else f"Item #{order_item.item_id}"
            
            table_data.append([
                item_name,
                str(order_item.qty),
                f"${order_item.price:.2f}",
                f"${(order_item.qty * order_item.price):.2f}"
            ])
        
        # Create table
        table = Table(table_data, colWidths=[3*inch, 0.8*inch, 1*inch, 1*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
        ]))
        
        story.append(table)
        story.append(Spacer(1, 20))
        
        # Totals
        totals_data = []
        if hasattr(order, 'subtotal') and order.subtotal:
            totals_data.append(['Subtotal:', f"${order.subtotal:.2f}"])
        if hasattr(order, 'tax') and order.tax:
            totals_data.append(['Tax:', f"${order.tax:.2f}"])
        if hasattr(order, 'service_charge') and order.service_charge:
            totals_data.append(['Service Charge:', f"${order.service_charge:.2f}"])
        if hasattr(order, 'discount_amount') and order.discount_amount:
            totals_data.append(['Discount:', f"-${order.discount_amount:.2f}"])
        
        totals_data.append(['<b>TOTAL:</b>', f"<b>${order.total:.2f}</b>"])
        
        totals_table = Table(totals_data, colWidths=[4*inch, 1.5*inch])
        totals_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 14),
            ('TOPPADDING', (0, -1), (-1, -1), 10),
            ('LINEABOVE', (0, -1), (-1, -1), 2, colors.black),
        ]))
        
        story.append(totals_table)
        story.append(Spacer(1, 30))
        
        # Footer
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=9,
            alignment=TA_CENTER,
            textColor=colors.grey
        )
        
        story.append(Paragraph("Thank you for your business!", footer_style))
        story.append(Paragraph("Visit us again soon!", footer_style))
        
        if order.notes:
            story.append(Spacer(1, 10))
            story.append(Paragraph(f"<b>Notes:</b> {order.notes}", normal_style))
        
        # Build PDF
        doc.build(story)
        
        # Get PDF data
        pdf_data = buffer.getvalue()
        buffer.close()
        
        return pdf_data


class OrderService:
    """Service to handle complex order operations"""
    
    @staticmethod
    def create_order_with_finance_integration(
        session: Session,
        order_type: m.OrderType,
        items_data: List[Dict],
        customer_id: Optional[int] = None,
        table_id: Optional[int] = None,
        discount_code: Optional[str] = None,
        service_rate: Optional[float] = None,
        tax_rate: Optional[float] = None,
        notes: Optional[str] = None
    ) -> m.Order:
        try:
            # Create order
            order_data = {
                "order_type": order_type,
                "items": items_data,
                "customer_id": customer_id,
                "table_id": table_id,
                "discount_code": discount_code,
                "service_rate": service_rate,
                "tax_rate": tax_rate,
                "notes": notes
            }
            order = m.Order(**order_data)
            session.add(order)
            session.commit()
            session.refresh(order)
            
            # Create finance transaction if order is paid
            if order.status == m.OrderStatus.paid:
                FinanceIntegrationService.create_order_transaction(session, order)
            
            # Update customer stats if customer exists
            if order.customer_id:
                CustomerService.update_customer_stats(session, order.customer_id, order.total)
            
            return order
            
        except Exception as e:
            logger.error(f"Failed to create order with finance integration: {e}")
            session.rollback()
            raise ValidationError(f"Failed to create order: {str(e)}")
    
    @staticmethod
    def update_order_status(session: Session, order_id: int, new_status: m.OrderStatus) -> m.Order:
        """Update order status and handle finance implications"""
        try:
            order = session.get(m.Order, order_id)
            if not order:
                raise ValidationError(f"Order {order_id} not found")
            
            old_status = order.status
            order.status = new_status
            order.updated_at = datetime.utcnow()
            
            # Handle finance integration based on status change
            if new_status == m.OrderStatus.paid and old_status != m.OrderStatus.paid:
                if not order.finance_transaction_id:
                    FinanceIntegrationService.create_order_transaction(session, order)
            
            elif new_status == m.OrderStatus.cancelled and old_status == m.OrderStatus.paid:
                if order.finance_transaction_id:
                    FinanceIntegrationService.handle_order_refund(session, order, order.total)
            
            if new_status in [m.OrderStatus.delivered, m.OrderStatus.paid]:
                order.completed_at = datetime.utcnow()
            
            session.add(order)
            session.commit()
            session.refresh(order)
            
            logger.info(f"Updated order {order_id} status from {old_status} to {new_status}")
            return order
            
        except Exception as e:
            logger.error(f"Failed to update order status: {e}")
            session.rollback()
            raise ValidationError(f"Failed to update order status: {str(e)}")


class DeliveryService:
    """Service to handle delivery operations"""
    
    @staticmethod
    def assign_delivery_staff(session: Session, order_id: int, driver_name: str) -> m.DriverAssignment:
        """Assign delivery staff to an order"""
        try:
            # Check if assignment already exists
            existing_assignment = session.exec(
                select(m.DriverAssignment).where(m.DriverAssignment.order_id == order_id)
            ).first()
            
            if existing_assignment:
                existing_assignment.driver_name = driver_name
                existing_assignment.updated_at = datetime.utcnow()
                assignment = existing_assignment
            else:
                assignment = m.DriverAssignment(
                    order_id=order_id,
                    driver_name=driver_name,
                    status=m.DeliveryStatus.queued
                )
                session.add(assignment)
            
            session.commit()
            session.refresh(assignment)
            
            logger.info(f"Assigned driver {driver_name} to order {order_id}")
            return assignment
            
        except Exception as e:
            logger.error(f"Failed to assign delivery staff: {e}")
            session.rollback()
            raise ValidationError(f"Failed to assign delivery staff: {str(e)}")
    
    @staticmethod
    def update_delivery_status(session: Session, order_id: int, status: m.DeliveryStatus) -> m.DriverAssignment:
        """Update delivery status"""
        try:
            assignment = session.exec(
                select(m.DriverAssignment).where(m.DriverAssignment.order_id == order_id)
            ).first()
            
            if not assignment:
                raise ValidationError(f"No delivery assignment found for order {order_id}")
            
            assignment.status = status
            assignment.updated_at = datetime.utcnow()
            session.add(assignment)
            
            # Update order status if delivered
            if status == m.DeliveryStatus.delivered:
                OrderService.update_order_status(session, order_id, m.OrderStatus.delivered)
            
            session.commit()
            session.refresh(assignment)
            
            logger.info(f"Updated delivery status for order {order_id} to {status}")
            return assignment
            
        except Exception as e:
            logger.error(f"Failed to update delivery status: {e}")
            session.rollback()
            raise ValidationError(f"Failed to update delivery status: {str(e)}")


class CategoryService:
    """Service to handle hierarchical category operations"""
    
    @staticmethod
    def create_category(session: Session, name: str, parent_id: Optional[int] = None, description: Optional[str] = None) -> m.Category:
        """Create a new category with proper hierarchy"""
        try:
            level = 1
            if parent_id:
                parent = session.get(m.Category, parent_id)
                if not parent:
                    raise ValidationError(f"Parent category {parent_id} not found")
                if parent.level >= 3:
                    raise ValidationError("Maximum category depth (3 levels) exceeded")
                level = parent.level + 1
            
            category = m.Category(
                name=name,
                parent_id=parent_id,
                level=level,
                description=description
            )
            
            session.add(category)
            session.commit()
            session.refresh(category)
            
            logger.info(f"Created category {category.id}: {name} (level {level})")
            return category
            
        except Exception as e:
            logger.error(f"Failed to create category: {e}")
            session.rollback()
            raise ValidationError(f"Failed to create category: {str(e)}")
    
    @staticmethod
    def get_category_hierarchy(session: Session) -> List[m.Category]:
        """Get all active categories for dropdown selection"""
        try:
            categories = session.exec(
                select(m.Category)
                .where(m.Category.is_active == True)
                .order_by(m.Category.name_en)
            ).all()
            
            return categories
        except Exception as e:
            logger.error(f"Failed to get categories: {e}")
            return []
