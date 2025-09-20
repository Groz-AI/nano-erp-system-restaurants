"""
Data validation schemas and utilities for the Restaurant ERP system.
Provides comprehensive validation for all data inputs and business logic.
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, validator, Field
from enum import Enum


class ValidationError(Exception):
    """Custom validation error for business logic violations"""
    def __init__(self, message: str, field: str = None):
        self.message = message
        self.field = field
        super().__init__(message)


# POS Validation Schemas
class OrderItemValidation(BaseModel):
    item_id: int = Field(..., gt=0, description="Item ID must be positive")
    qty: float = Field(..., gt=0, description="Quantity must be positive")
    price: Optional[float] = Field(None, ge=0, description="Price must be non-negative")
    
    @validator('qty')
    def validate_quantity(cls, v):
        if v <= 0:
            raise ValueError("Quantity must be greater than 0")
        if v > 1000:
            raise ValueError("Quantity cannot exceed 1000 items")
        return v


class OrderValidation(BaseModel):
    customer_id: Optional[int] = Field(None, gt=0)
    items: List[OrderItemValidation] = Field(..., min_items=1, description="Order must have at least one item")
    service_charge_percent: float = Field(0, ge=0, le=100, description="Service charge must be between 0-100%")
    tax_percent: float = Field(0, ge=0, le=100, description="Tax must be between 0-100%")
    
    @validator('items')
    def validate_items(cls, v):
        if not v:
            raise ValueError("Order must contain at least one item")
        if len(v) > 50:
            raise ValueError("Order cannot contain more than 50 items")
        return v


# Inventory Validation Schemas
class ItemValidation(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Item name required")
    sku: str = Field(..., min_length=1, max_length=50, description="SKU required")
    price: float = Field(..., ge=0, description="Price must be non-negative")
    cost: float = Field(..., ge=0, description="Cost must be non-negative")
    vat_rate: float = Field(0, ge=0, le=1, description="VAT rate must be between 0-100%")
    category_id: int = Field(..., gt=0, description="Category ID required")
    
    @validator('name')
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError("Item name cannot be empty")
        return v.strip()
    
    @validator('sku')
    def validate_sku(cls, v):
        if not v.strip():
            raise ValueError("SKU cannot be empty")
        return v.strip().upper()
    
    @validator('price')
    def validate_price_vs_cost(cls, v, values):
        if 'cost' in values and v < values['cost']:
            raise ValueError("Price should not be less than cost")
        return v


class StockMovementValidation(BaseModel):
    item_id: int = Field(..., gt=0, description="Item ID required")
    qty: float = Field(..., description="Quantity required")
    movement_type: str = Field(..., description="Movement type required")
    reference: Optional[str] = Field(None, max_length=100)
    
    @validator('qty')
    def validate_quantity(cls, v):
        if v == 0:
            raise ValueError("Quantity cannot be zero")
        if abs(v) > 10000:
            raise ValueError("Quantity cannot exceed 10,000 units")
        return v
    
    @validator('movement_type')
    def validate_movement_type(cls, v):
        valid_types = ['purchase', 'sale', 'adjustment', 'transfer', 'production']
        if v.lower() not in valid_types:
            raise ValueError(f"Movement type must be one of: {', '.join(valid_types)}")
        return v.lower()


# Finance Validation Schemas
class TransactionValidation(BaseModel):
    account_id: int = Field(..., gt=0, description="Account ID required")
    amount: float = Field(..., description="Amount required")
    transaction_type: str = Field(..., description="Transaction type required")
    description: str = Field(..., min_length=1, max_length=200, description="Description required")
    reference: Optional[str] = Field(None, max_length=100)
    
    @validator('amount')
    def validate_amount(cls, v):
        if v == 0:
            raise ValueError("Transaction amount cannot be zero")
        if abs(v) > 1000000:
            raise ValueError("Transaction amount cannot exceed 1,000,000")
        return round(v, 2)
    
    @validator('transaction_type')
    def validate_transaction_type(cls, v):
        valid_types = ['debit', 'credit']
        if v.lower() not in valid_types:
            raise ValueError(f"Transaction type must be one of: {', '.join(valid_types)}")
        return v.lower()


class PaymentValidation(BaseModel):
    order_id: int = Field(..., gt=0, description="Order ID required")
    amount: float = Field(..., gt=0, description="Payment amount must be positive")
    method: str = Field(..., description="Payment method required")
    reference: Optional[str] = Field(None, max_length=100)
    
    @validator('amount')
    def validate_amount(cls, v):
        if v <= 0:
            raise ValueError("Payment amount must be positive")
        if v > 100000:
            raise ValueError("Payment amount cannot exceed 100,000")
        return round(v, 2)
    
    @validator('method')
    def validate_payment_method(cls, v):
        valid_methods = ['cash', 'card', 'bank_transfer', 'digital_wallet']
        if v.lower() not in valid_methods:
            raise ValueError(f"Payment method must be one of: {', '.join(valid_methods)}")
        return v.lower()


# CRM Validation Schemas
class CustomerValidation(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Customer name required")
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=100)
    loyalty_points: int = Field(0, ge=0, description="Loyalty points must be non-negative")
    
    @validator('name')
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError("Customer name cannot be empty")
        return v.strip()
    
    @validator('phone')
    def validate_phone(cls, v):
        if v and len(v.strip()) < 10:
            raise ValueError("Phone number must be at least 10 digits")
        return v.strip() if v else None
    
    @validator('email')
    def validate_email(cls, v):
        if v and '@' not in v:
            raise ValueError("Invalid email format")
        return v.strip().lower() if v else None


# Business Logic Validators
class BusinessRuleValidator:
    """Validates business rules and constraints"""
    
    @staticmethod
    def validate_stock_availability(item_id: int, required_qty: float, session) -> bool:
        """Check if sufficient stock is available"""
        from app.models import StockMovement
        from sqlmodel import select, func
        
        stock_query = select(func.coalesce(func.sum(StockMovement.qty), 0)).where(
            StockMovement.item_id == item_id
        )
        current_stock = session.exec(stock_query).first() or 0
        
        if current_stock < required_qty:
            raise ValidationError(
                f"Insufficient stock. Available: {current_stock}, Required: {required_qty}",
                field="quantity"
            )
        return True
    
    @staticmethod
    def validate_order_total(order_items: List[dict], session) -> float:
        """Validate and calculate order total"""
        from app.models import Item
        
        total = 0.0
        for item_data in order_items:
            item = session.get(Item, item_data['item_id'])
            if not item:
                raise ValidationError(f"Item with ID {item_data['item_id']} not found")
            
            if not item.active:
                raise ValidationError(f"Item '{item.name}' is not active")
            
            if not item.is_menu_item:
                raise ValidationError(f"Item '{item.name}' is not available for sale")
            
            subtotal = item.price * item_data['qty']
            total += subtotal
        
        return round(total, 2)
    
    @staticmethod
    def validate_payment_amount(order_total: float, payment_amount: float) -> bool:
        """Validate payment amount against order total"""
        if payment_amount < order_total:
            raise ValidationError(
                f"Payment amount ({payment_amount}) is less than order total ({order_total})",
                field="amount"
            )
        return True
    
    @staticmethod
    def validate_account_balance(account_id: int, transaction_amount: float, session) -> bool:
        """Validate account has sufficient balance for debit transactions"""
        from app.models import Account
        
        account = session.get(Account, account_id)
        if not account:
            raise ValidationError(f"Account with ID {account_id} not found")
        
        if transaction_amount < 0 and abs(transaction_amount) > account.balance:
            raise ValidationError(
                f"Insufficient balance. Available: {account.balance}, Required: {abs(transaction_amount)}",
                field="amount"
            )
        return True


# Utility Functions
def validate_decimal_precision(value: float, decimal_places: int = 2) -> float:
    """Ensure decimal values have correct precision"""
    return round(float(Decimal(str(value))), decimal_places)


def sanitize_string(value: str, max_length: int = None) -> str:
    """Sanitize and validate string inputs"""
    if not isinstance(value, str):
        raise ValidationError("Value must be a string")
    
    sanitized = value.strip()
    if not sanitized:
        raise ValidationError("Value cannot be empty")
    
    if max_length and len(sanitized) > max_length:
        raise ValidationError(f"Value exceeds maximum length of {max_length}")
    
    return sanitized


def validate_positive_number(value: float, field_name: str = "value") -> float:
    """Validate that a number is positive"""
    if not isinstance(value, (int, float)):
        raise ValidationError(f"{field_name} must be a number")
    
    if value <= 0:
        raise ValidationError(f"{field_name} must be positive")
    
    return float(value)
