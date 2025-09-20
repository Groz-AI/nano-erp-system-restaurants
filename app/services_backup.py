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
                amount=order.total,
                description=f"Order #{order.id} - {order.order_type.value}",
                reference=str(order.id)
            )
            
            session.add(transaction)
            session.commit()
            session.refresh(transaction)
            
            # Update account balance
            revenue_account.balance += order.total
            session.add(revenue_account)
            
            # Link transaction to order
            order.finance_transaction_id = transaction.id
            session.add(order)
            session.commit()
            
            logger.info(f"Created finance transaction {transaction.id} for order {order.id}")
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
    def get_category_hierarchy(session: Session) -> List[Dict[str, Any]]:
        """Get complete category hierarchy"""
        try:
            categories = session.exec(select(m.Category).where(m.Category.active == True)).all()
            
            # Build hierarchy
            hierarchy = []
            category_map = {cat.id: cat for cat in categories}
            
            for category in categories:
                if category.level == 1:  # Main categories
                    cat_dict = {
                        "id": category.id,
                        "name": category.name,
                        "level": category.level,
                        "description": category.description,
                        "children": []
                    }
                    
                    # Add subcategories
                    for sub_cat in categories:
                        if sub_cat.parent_id == category.id:
                            sub_dict = {
                                "id": sub_cat.id,
                                "name": sub_cat.name,
                                "level": sub_cat.level,
                                "description": sub_cat.description,
                                "children": []
                            }
                            
                            # Add sub-subcategories
                            for sub_sub_cat in categories:
                                if sub_sub_cat.parent_id == sub_cat.id:
                                    sub_sub_dict = {
                                        "id": sub_sub_cat.id,
                                        "name": sub_sub_cat.name,
                                        "level": sub_sub_cat.level,
                                        "description": sub_sub_cat.description,
                                        "children": []
                                    }
                                    sub_dict["children"].append(sub_sub_dict)
                            
                            cat_dict["children"].append(sub_dict)
                    
                    hierarchy.append(cat_dict)
            
            return hierarchy
            
        except Exception as e:
            logger.error(f"Failed to get category hierarchy: {e}")
            return []
