from __future__ import annotations

import os
from datetime import datetime
from typing import Iterator

from sqlmodel import SQLModel, Session, create_engine, select
from app import models as m

# Simplified database configuration - SQLite only for standalone operation
DATABASE_URL = "sqlite:///erp.db"

# Create SQLite engine with optimized settings
engine = create_engine(
    DATABASE_URL,
    echo=False,  # Set to True for SQL debugging
    connect_args={
        "check_same_thread": False,
        "timeout": 30,
        "isolation_level": None
    }
)


def init_db():
    """Initialize database tables and seed demo data"""
    SQLModel.metadata.create_all(engine)
    seed_demo_data()

def create_db_and_tables():
    """Create database tables"""
    SQLModel.metadata.create_all(engine)
    seed_demo_data()


def seed_demo_data():
    """Seed database with demo data"""
    with Session(engine) as session:
        # Check if data already exists
        if session.exec(select(m.Branch)).first():
            return
        
        # Create branch
        branch = m.Branch(name="Main Branch")
        session.add(branch)
        session.commit()
        session.refresh(branch)
        
        # Create floor and tables
        floor = m.Floor(name="Ground Floor", branch_id=branch.id)
        session.add(floor)
        session.commit()
        session.refresh(floor)
        
        for i in range(1, 11):
            table = m.TableEntity(code=f"T{i:02d}", seats=4, floor_id=floor.id)
            session.add(table)
        
        session.commit()
        
        # Create demo users with different roles
        demo_users = [
            m.User(username="admin", password_hash="admin", full_name="System Administrator", 
                   email="admin@restaurant.com", role=m.UserRole.admin, branch_id=branch.id),
            m.User(username="manager", password_hash="manager", full_name="Restaurant Manager", 
                   email="manager@restaurant.com", role=m.UserRole.manager, branch_id=branch.id),
            m.User(username="staff", password_hash="staff", full_name="Staff Member", 
                   email="staff@restaurant.com", role=m.UserRole.staff, branch_id=branch.id),
            m.User(username="finance", password_hash="finance", full_name="Finance Officer", 
                   email="finance@restaurant.com", role=m.UserRole.finance, branch_id=branch.id),
            m.User(username="delivery", password_hash="delivery", full_name="Delivery Driver", 
                   email="delivery@restaurant.com", role=m.UserRole.delivery_staff, branch_id=branch.id),
        ]
        
        for user in demo_users:
            session.add(user)
        
        session.commit()
        
        # Seed default categories
        if not session.exec(select(m.Category)).first():
            default_categories = [
                m.Category(name_en="Grills", name_ar="مشويات", is_active=True, description="Grilled items and BBQ"),
                m.Category(name_en="Pizza", name_ar="بيتزا", is_active=True, description="Pizza varieties"),
                m.Category(name_en="Manakish", name_ar="مناقيش", is_active=True, description="Traditional Manakish"),
                m.Category(name_en="Salads", name_ar="سلطات", is_active=True, description="Fresh salads and appetizers"),
            ]
            session.add_all(default_categories)
            session.commit()
            
            # Seed sample items for each category
            items = [
                # Grills category
                m.Item(name="Mixed Grill", sku="GR001", price=15.0, cost=8.0, vat_rate=0.15, active=True, category_id=default_categories[0].id, is_menu_item=True),
                m.Item(name="Chicken Shawarma", sku="GR002", price=8.0, cost=4.0, vat_rate=0.15, active=True, category_id=default_categories[0].id, is_menu_item=True),
                m.Item(name="Lamb Kebab", sku="GR003", price=12.0, cost=6.5, vat_rate=0.15, active=True, category_id=default_categories[0].id, is_menu_item=True),
                m.Item(name="فراخ شواية", sku="GR004", price=10.0, cost=5.0, vat_rate=0.15, active=True, category_id=default_categories[0].id, is_menu_item=True),
                m.Item(name="فراخ جريل", sku="GR005", price=9.0, cost=4.5, vat_rate=0.15, active=True, category_id=default_categories[0].id, is_menu_item=True),
                
                # Pizza category
                m.Item(name="Margherita Pizza", sku="PZ001", price=10.0, cost=4.5, vat_rate=0.15, active=True, category_id=default_categories[1].id, is_menu_item=True),
                m.Item(name="Pepperoni Pizza", sku="PZ002", price=12.0, cost=5.5, vat_rate=0.15, active=True, category_id=default_categories[1].id, is_menu_item=True),
                m.Item(name="Vegetarian Pizza", sku="PZ003", price=11.0, cost=5.0, vat_rate=0.15, active=True, category_id=default_categories[1].id, is_menu_item=True),
                
                # Manakish category
                m.Item(name="Zaatar Manakish", sku="MN001", price=3.5, cost=1.5, vat_rate=0.15, active=True, category_id=default_categories[2].id, is_menu_item=True),
                m.Item(name="Cheese Manakish", sku="MN002", price=4.0, cost=2.0, vat_rate=0.15, active=True, category_id=default_categories[2].id, is_menu_item=True),
                m.Item(name="Labneh Manakish", sku="MN003", price=4.5, cost=2.2, vat_rate=0.15, active=True, category_id=default_categories[2].id, is_menu_item=True),
                
                # Salads category
                m.Item(name="Tabbouleh", sku="SL001", price=6.0, cost=2.5, vat_rate=0.15, active=True, category_id=default_categories[3].id, is_menu_item=True),
                m.Item(name="Fattoush", sku="SL002", price=5.5, cost=2.2, vat_rate=0.15, active=True, category_id=default_categories[3].id, is_menu_item=True),
                m.Item(name="Greek Salad", sku="SL003", price=7.0, cost=3.0, vat_rate=0.15, active=True, category_id=default_categories[3].id, is_menu_item=True),
            ]
            session.add_all(items)
            session.commit()
        # Seed customers
        if not session.exec(select(m.Customer)).first():
            cust = m.Customer(name="John Doe", phone="0500000000", loyalty_points=0)
            session.add(cust)
            session.commit()
            session.add(m.Address(customer_id=cust.id, line1="123 Main St", city="Center", notes="Near park"))
            session.commit()
        # Seed finance accounts
        if not session.exec(select(m.Account)).first():
            accounts = [
                m.Account(name="Cash Register", account_type=m.AccountType.cash, balance=500.0),
                m.Account(name="Main Bank Account", account_type=m.AccountType.bank, balance=10000.0),
                m.Account(name="Credit Card Terminal", account_type=m.AccountType.credit_card, balance=0.0),
                m.Account(name="Digital Wallet", account_type=m.AccountType.digital_wallet, balance=0.0),
                m.Account(name="Operating Expenses", account_type=m.AccountType.expense, balance=0.0),
                m.Account(name="Sales Revenue", account_type=m.AccountType.revenue, balance=0.0),
            ]
            session.add_all(accounts)
            session.commit()
            # Seed payment method configs
            payment_methods = [
                m.PaymentMethodConfig(name="Cash", method_type=m.PaymentMethod.cash, account_id=accounts[0].id),
                m.PaymentMethodConfig(name="Visa", method_type=m.PaymentMethod.card, account_id=accounts[2].id, fee_percentage=2.5),
                m.PaymentMethodConfig(name="MasterCard", method_type=m.PaymentMethod.card, account_id=accounts[2].id, fee_percentage=2.5),
                m.PaymentMethodConfig(name="PayPal", method_type=m.PaymentMethod.wallet, account_id=accounts[3].id, fee_percentage=3.0),
            ]
            session.add_all(payment_methods)
            session.commit()


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
