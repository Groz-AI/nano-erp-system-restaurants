"""
Middleware for error handling, logging, and request validation
"""

import logging
import time
from typing import Callable
from fastapi import Request, Response, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from app.validators import ValidationError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DatabaseErrorHandler:
    """Handle database-related errors with proper logging and user-friendly messages"""
    
    @staticmethod
    def handle_integrity_error(error: IntegrityError) -> HTTPException:
        """Handle database integrity constraint violations"""
        error_msg = str(error.orig)
        
        if "UNIQUE constraint failed" in error_msg:
            return HTTPException(
                status_code=409,
                detail="A record with this information already exists"
            )
        elif "FOREIGN KEY constraint failed" in error_msg:
            return HTTPException(
                status_code=400,
                detail="Referenced record does not exist"
            )
        elif "NOT NULL constraint failed" in error_msg:
            return HTTPException(
                status_code=400,
                detail="Required field is missing"
            )
        else:
            logger.error(f"Database integrity error: {error_msg}")
            return HTTPException(
                status_code=400,
                detail="Data validation error occurred"
            )
    
    @staticmethod
    def handle_sqlalchemy_error(error: SQLAlchemyError) -> HTTPException:
        """Handle general SQLAlchemy errors"""
        logger.error(f"Database error: {str(error)}")
        return HTTPException(
            status_code=500,
            detail="Database operation failed"
        )


async def error_handling_middleware(request: Request, call_next: Callable) -> Response:
    """Global error handling middleware"""
    start_time = time.time()
    
    try:
        response = await call_next(request)
        
        # Log successful requests
        process_time = time.time() - start_time
        logger.info(
            f"{request.method} {request.url.path} - "
            f"Status: {response.status_code} - "
            f"Time: {process_time:.3f}s"
        )
        
        return response
        
    except ValidationError as e:
        logger.warning(f"Validation error: {e.message}")
        return JSONResponse(
            status_code=422,
            content={
                "error": "Validation Error",
                "message": e.message,
                "field": e.field
            }
        )
    
    except IntegrityError as e:
        error_handler = DatabaseErrorHandler()
        http_exception = error_handler.handle_integrity_error(e)
        return JSONResponse(
            status_code=http_exception.status_code,
            content={"error": "Database Error", "message": http_exception.detail}
        )
    
    except SQLAlchemyError as e:
        error_handler = DatabaseErrorHandler()
        http_exception = error_handler.handle_sqlalchemy_error(e)
        return JSONResponse(
            status_code=http_exception.status_code,
            content={"error": "Database Error", "message": http_exception.detail}
        )
    
    except HTTPException as e:
        return JSONResponse(
            status_code=e.status_code,
            content={"error": "HTTP Error", "message": e.detail}
        )
    
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal Server Error",
                "message": "An unexpected error occurred"
            }
        )


class TransactionManager:
    """Context manager for database transactions with automatic rollback"""
    
    def __init__(self, session):
        self.session = session
        self._transaction = None
    
    def __enter__(self):
        self._transaction = self.session.begin()
        return self.session
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self._transaction.rollback()
            logger.error(f"Transaction rolled back due to: {exc_val}")
        else:
            self._transaction.commit()
            logger.info("Transaction committed successfully")


def validate_request_data(data: dict, required_fields: list) -> dict:
    """Validate that required fields are present in request data"""
    missing_fields = []
    
    for field in required_fields:
        if field not in data or data[field] is None or data[field] == "":
            missing_fields.append(field)
    
    if missing_fields:
        raise ValidationError(
            f"Missing required fields: {', '.join(missing_fields)}",
            field=missing_fields[0]
        )
    
    return data


def log_business_event(event_type: str, details: dict, user_id: int = None):
    """Log important business events for audit trail"""
    logger.info(
        f"Business Event: {event_type} - "
        f"User: {user_id} - "
        f"Details: {details}"
    )
