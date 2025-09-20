from __future__ import annotations

from datetime import datetime
from sqlmodel import SQLModel, Field, Relationship
from typing import Optional, List
from enum import Enum


# --- Admin / Setup ---
class UserRole(str, Enum):
    admin = "admin"
    manager = "manager"
    staff = "staff"
    finance = "finance"
    delivery_staff = "delivery_staff"


class Branch(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(unique=True)
    password_hash: str  # In production, use proper password hashing
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: UserRole = Field(default=UserRole.staff)
    active: bool = True
    branch_id: Optional[int] = Field(default=None, foreign_key="branch.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_login: Optional[datetime] = None


class Floor(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    branch_id: Optional[int] = Field(default=None, foreign_key="branch.id")


class TableEntity(SQLModel, table=True):
    __tablename__ = "table_entity"
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str
    seats: int = 2
    floor_id: Optional[int] = Field(default=None, foreign_key="floor.id")


class TaxSetting(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = "VAT"
    rate: float = 0.15


class ServiceChargeSetting(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    rate: float = 0.10


# --- Inventory ---
class Category(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name_en: str  # English name
    name_ar: str  # Arabic name
    is_active: bool = True
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None
    
    # For backward compatibility and display
    @property
    def name(self) -> str:
        return self.name_en


class Item(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    sku: Optional[str] = None
    category_id: Optional[int] = Field(default=None, foreign_key="category.id")
    price: float = 0.0
    cost: float = 0.0
    vat_rate: float = 0.0
    active: bool = True
    is_menu_item: bool = True  # False indicates raw material/ingredient


class Supplier(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    phone: Optional[str] = None


class PurchaseOrder(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    supplier_id: int = Field(foreign_key="supplier.id")
    status: str = Field(default="open")  # open -> received -> closed
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PurchaseOrderItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    po_id: int = Field(foreign_key="purchaseorder.id")
    item_id: int = Field(foreign_key="item.id")
    qty: float
    uom: str = "unit"
    cost: float


class StockMovementType(str, Enum):
    receive = "receive"
    return_supplier = "return_supplier"
    wastage = "wastage"
    adjust = "adjust"
    sale = "sale"


class StockMovement(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    item_id: int = Field(foreign_key="item.id")
    qty: float
    movement_type: StockMovementType
    reference: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Recipe(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    menu_item_id: int = Field(foreign_key="item.id")


class RecipeIngredient(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id")
    ingredient_item_id: int = Field(foreign_key="item.id")
    qty: float
    uom: str = "unit"


# --- Discount System ---
class DiscountType(str, Enum):
    percentage = "percentage"
    fixed_amount = "fixed_amount"
    buy_x_get_y = "buy_x_get_y"

class DiscountScope(str, Enum):
    order = "order"
    item = "item"
    category = "category"

class Discount(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    code: Optional[str] = None  # Coupon code
    discount_type: DiscountType
    scope: DiscountScope
    value: float  # percentage or fixed amount
    min_order_amount: float = 0.0
    max_discount_amount: Optional[float] = None
    item_id: Optional[int] = Field(default=None, foreign_key="item.id")
    category_id: Optional[int] = Field(default=None, foreign_key="category.id")
    active: bool = True
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    usage_limit: Optional[int] = None
    usage_count: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)

# --- CRM & Delivery ---
class Customer(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    loyalty_points: int = 0
    total_orders: int = 0
    total_spent: float = 0.0
    preferred_payment_method: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_order_date: Optional[datetime] = None


class Driver(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    active: bool = True


class Address(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    customer_id: int = Field(foreign_key="customer.id")
    line1: str
    city: Optional[str] = None
    notes: Optional[str] = None


class DeliveryStatus(str, Enum):
    queued = "queued"
    out_for_delivery = "out_for_delivery"
    delivered = "delivered"


class DriverAssignment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: Optional[int] = Field(default=None, foreign_key="order.id")
    driver_name: Optional[str] = None
    status: DeliveryStatus = Field(default=DeliveryStatus.queued)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# --- Finance ---
class AccountType(str, Enum):
    cash = "cash"
    bank = "bank"
    credit_card = "credit_card"
    digital_wallet = "digital_wallet"
    expense = "expense"
    revenue = "revenue"
    asset = "asset"
    liability = "liability"
    equity = "equity"


class Account(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    account_type: AccountType
    balance: float = 0.0
    active: bool = True
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None


class TransactionType(str, Enum):
    sale = "sale"
    refund = "refund"
    expense = "expense"
    transfer = "transfer"
    adjustment = "adjustment"


class Transaction(SQLModel, table=True):
    __tablename__ = "finance_transaction"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    account_id: Optional[int] = Field(default=None, foreign_key="account.id")
    transaction_type: TransactionType
    amount: float
    description: Optional[str] = None
    reference: Optional[str] = None  # order_id, expense_id, etc.
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PaymentMethod(str, Enum):
    cash = "cash"
    card = "card"
    wallet = "wallet"


class PaymentMethodConfig(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str  # "Cash", "Visa", "MasterCard", "PayPal", etc.
    method_type: PaymentMethod  # cash, card, wallet
    account_id: Optional[int] = Field(default=None, foreign_key="account.id")
    active: bool = True
    fee_percentage: float = 0.0  # Processing fee %
    fee_fixed: float = 0.0  # Fixed processing fee


class Expense(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    category: str  # "Rent", "Utilities", "Supplies", etc.
    amount: float
    description: str
    account_id: int = Field(foreign_key="account.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    receipt_url: Optional[str] = None


# --- POS ---
class OrderType(str, Enum):
    dine_in = "dine_in"
    takeaway = "takeaway"
    delivery = "delivery"


class Shift(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    opened_at: datetime = Field(default_factory=datetime.utcnow)
    closed_at: Optional[datetime] = None
    opening_float: float = 0.0
    closing_cash: Optional[float] = None


class OrderStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"
    preparing = "preparing"
    ready = "ready"
    delivered = "delivered"
    paid = "paid"
    cancelled = "cancelled"
    refunded = "refunded"


class Order(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_no: Optional[str] = Field(default=None, unique=True)  # Unique order number
    branch_id: Optional[int] = Field(default=None, foreign_key="branch.id")
    order_type: OrderType = Field(default=OrderType.dine_in)
    table_id: Optional[int] = Field(default=None, foreign_key="table_entity.id")
    table_number: Optional[str] = None
    customer_id: Optional[int] = Field(default=None, foreign_key="customer.id")
    status: OrderStatus = Field(default=OrderStatus.pending)
    payment_method: Optional[str] = None
    driver_name: Optional[str] = None
    subtotal: float = 0.0
    sub_total: float = 0.0
    discount_amount: float = 0.0
    discount_id: Optional[int] = Field(default=None, foreign_key="discount.id")
    service_charge: float = 0.0
    tax: float = 0.0
    tax_total: float = 0.0
    total: float = 0.0
    grand_total: float = 0.0
    notes: Optional[str] = None  # Special requests/comments
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Finance integration
    finance_transaction_id: Optional[int] = Field(default=None, foreign_key="finance_transaction.id")


class OrderItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id")
    item_id: int = Field(foreign_key="item.id")
    qty: float
    price: float
    notes: Optional[str] = None
    # Category snapshot for consistent reporting
    category_id: Optional[int] = None
    category_name_en: Optional[str] = None
    category_name_ar: Optional[str] = None


class Payment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id")
    method: PaymentMethod
    amount: float
    reference: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# --- Finance Module ---
class InvoiceStatus(str, Enum):
    draft = "draft"
    sent = "sent"
    paid = "paid"
    overdue = "overdue"
    cancelled = "cancelled"

class Invoice(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    invoice_no: str = Field(unique=True)
    order_id: int = Field(foreign_key="order.id")
    customer_id: Optional[int] = Field(default=None, foreign_key="customer.id")
    amount: float
    tax_amount: float = 0.0
    total_amount: float
    status: InvoiceStatus = Field(default=InvoiceStatus.draft)
    due_date: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    paid_at: Optional[datetime] = None
    notes: Optional[str] = None

class PaymentRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    invoice_id: int = Field(foreign_key="invoice.id")
    method: PaymentMethod
    amount: float
    reference: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    notes: Optional[str] = None

class AccountsReceivable(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    customer_id: int = Field(foreign_key="customer.id")
    invoice_id: int = Field(foreign_key="invoice.id")
    amount: float
    due_date: datetime
    balance: float
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None

class AccountsPayable(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    supplier_id: int = Field(foreign_key="supplier.id")
    invoice_ref: str
    amount: float
    due_date: datetime
    balance: float
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None

class TaxRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    invoice_id: int = Field(foreign_key="invoice.id")
    tax_type: str = "VAT"  # VAT, Sales Tax, etc.
    rate: float
    base_amount: float
    tax_amount: float
    created_at: datetime = Field(default_factory=datetime.utcnow)

class FinanceEntry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    account: str  # Account name (e.g., "Sales_Revenue", "VAT_Payable", "Cash", etc.)
    debit: float = 0.0
    credit: float = 0.0
    ref_order_id: Optional[int] = Field(default=None, foreign_key="order.id")
    ref_invoice_id: Optional[int] = Field(default=None, foreign_key="invoice.id")
    ts: datetime = Field(default_factory=datetime.utcnow)
    description: Optional[str] = None


class ReceiptHistory(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id")
    invoice_id: Optional[int] = Field(default=None, foreign_key="invoice.id")
    receipt_number: str
    receipt_content: str  # HTML content of the receipt
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    generated_by: Optional[int] = Field(default=None, foreign_key="user.id")
    print_count: int = 0
    last_printed_at: Optional[datetime] = None


