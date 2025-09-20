"""
WebSocket implementation for real-time updates and notifications
Simplified version without Redis dependency
"""

import json
import asyncio
from typing import Dict, Set
from fastapi import WebSocket, WebSocketDisconnect
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections for real-time updates"""
    
    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {
            "pos": set(),
            "inventory": set(),
            "finance": set(),
            "admin": set(),
            "all": set()
        }
    
    async def connect(self, websocket: WebSocket, channel: str = "all"):
        """Accept WebSocket connection and add to channel"""
        await websocket.accept()
        self.active_connections[channel].add(websocket)
        self.active_connections["all"].add(websocket)
        logger.info(f"Client connected to {channel} channel")
    
    def disconnect(self, websocket: WebSocket, channel: str = "all"):
        """Remove WebSocket connection from channel"""
        self.active_connections[channel].discard(websocket)
        self.active_connections["all"].discard(websocket)
        logger.info(f"Client disconnected from {channel} channel")
    
    async def send_personal_message(self, message: str, websocket: WebSocket):
        """Send message to specific WebSocket connection"""
        try:
            await websocket.send_text(message)
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")
    
    async def broadcast_to_channel(self, message: dict, channel: str):
        """Broadcast message to all connections in a channel"""
        if channel not in self.active_connections:
            return
        
        message_str = json.dumps({
            **message,
            "timestamp": datetime.now().isoformat(),
            "channel": channel
        })
        
        disconnected = set()
        for connection in self.active_connections[channel]:
            try:
                await connection.send_text(message_str)
            except Exception as e:
                logger.error(f"Error broadcasting to connection: {e}")
                disconnected.add(connection)
        
        # Remove disconnected connections
        for connection in disconnected:
            self.active_connections[channel].discard(connection)
            self.active_connections["all"].discard(connection)
    
    async def broadcast_to_all(self, message: dict):
        """Broadcast message to all active connections"""
        await self.broadcast_to_channel(message, "all")


# Global connection manager instance
manager = ConnectionManager()


class NotificationService:
    """Service for sending real-time notifications"""
    
    @staticmethod
    async def notify_order_created(order_id: int, customer_name: str = None, total: float = 0):
        """Notify about new order creation"""
        message = {
            "type": "order_created",
            "data": {
                "order_id": order_id,
                "customer_name": customer_name,
                "total": total,
                "message": f"New order #{order_id} created"
            }
        }
        await manager.broadcast_to_channel(message, "pos")
        await manager.broadcast_to_channel(message, "admin")
    
    @staticmethod
    async def notify_payment_received(order_id: int, amount: float, method: str):
        """Notify about payment received"""
        message = {
            "type": "payment_received",
            "data": {
                "order_id": order_id,
                "amount": amount,
                "method": method,
                "message": f"Payment of ${amount:.2f} received for order #{order_id}"
            }
        }
        await manager.broadcast_to_channel(message, "pos")
        await manager.broadcast_to_channel(message, "finance")
    
    @staticmethod
    async def notify_stock_update(item_name: str, new_quantity: float, movement_type: str):
        """Notify about stock level changes"""
        message = {
            "type": "stock_update",
            "data": {
                "item_name": item_name,
                "new_quantity": new_quantity,
                "movement_type": movement_type,
                "message": f"Stock updated: {item_name} - {movement_type}"
            }
        }
        await manager.broadcast_to_channel(message, "inventory")
        await manager.broadcast_to_channel(message, "admin")
    
    @staticmethod
    async def notify_low_stock(item_name: str, current_quantity: float, minimum_threshold: float = 10):
        """Notify about low stock levels"""
        if current_quantity <= minimum_threshold:
            message = {
                "type": "low_stock_alert",
                "data": {
                    "item_name": item_name,
                    "current_quantity": current_quantity,
                    "threshold": minimum_threshold,
                    "message": f"Low stock alert: {item_name} ({current_quantity} remaining)",
                    "severity": "warning"
                }
            }
            await manager.broadcast_to_channel(message, "inventory")
            await manager.broadcast_to_channel(message, "admin")
    
    @staticmethod
    async def notify_financial_transaction(account_name: str, amount: float, transaction_type: str):
        """Notify about financial transactions"""
        message = {
            "type": "financial_transaction",
            "data": {
                "account_name": account_name,
                "amount": amount,
                "transaction_type": transaction_type,
                "message": f"Transaction: {transaction_type} ${amount:.2f} - {account_name}"
            }
        }
        await manager.broadcast_to_channel(message, "finance")
        await manager.broadcast_to_channel(message, "admin")
    
    @staticmethod
    async def notify_system_alert(message: str, severity: str = "info"):
        """Send system-wide alerts"""
        alert_message = {
            "type": "system_alert",
            "data": {
                "message": message,
                "severity": severity,
                "timestamp": datetime.now().isoformat()
            }
        }
        await manager.broadcast_to_all(alert_message)


# WebSocket endpoints
async def websocket_endpoint(websocket: WebSocket, channel: str = "all"):
    """Main WebSocket endpoint for real-time updates"""
    await manager.connect(websocket, channel)
    
    try:
        # Send welcome message
        welcome_message = {
            "type": "connection_established",
            "data": {
                "message": f"Connected to {channel} channel",
                "channel": channel
            }
        }
        await manager.send_personal_message(json.dumps(welcome_message), websocket)
        
        # Keep connection alive and handle incoming messages
        while True:
            try:
                data = await websocket.receive_text()
                message = json.loads(data)
                
                # Handle ping/pong for connection health
                if message.get("type") == "ping":
                    pong_message = {
                        "type": "pong",
                        "data": {"timestamp": datetime.now().isoformat()}
                    }
                    await manager.send_personal_message(json.dumps(pong_message), websocket)
                
            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                logger.warning("Received invalid JSON from WebSocket client")
            except Exception as e:
                logger.error(f"Error handling WebSocket message: {e}")
                break
    
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket, channel)


# Utility functions for integration with routers
async def emit_order_event(order_id: int, customer_name: str = None, total: float = 0):
    """Emit order creation event"""
    await NotificationService.notify_order_created(order_id, customer_name, total)


async def emit_payment_event(order_id: int, amount: float, method: str):
    """Emit payment received event"""
    await NotificationService.notify_payment_received(order_id, amount, method)


async def emit_stock_event(item_name: str, new_quantity: float, movement_type: str):
    """Emit stock update event"""
    await NotificationService.notify_stock_update(item_name, new_quantity, movement_type)
    await NotificationService.notify_low_stock(item_name, new_quantity)


async def emit_financial_event(account_name: str, amount: float, transaction_type: str):
    """Emit financial transaction event"""
    await NotificationService.notify_financial_transaction(account_name, amount, transaction_type)
