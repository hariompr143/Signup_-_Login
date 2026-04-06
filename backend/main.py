"""
FastAPI main application entry point.
Implements offline-first sync API with session-based authentication.
"""

from fastapi import FastAPI, Depends, HTTPException, status, Request, Response, Cookie
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime

# Local imports
from database import get_db, init_db, engine
from models import User, Device, SyncData, Activity, Base
from schemas import (
    UserSignupRequest, UserLoginRequest, UserResponse,
    DeviceRegisterRequest, DeviceResponse,
    SyncUploadRequest, SyncDownloadRequest, SyncDownloadResponse, SyncDataResponse,
    ActivityCreateRequest, ActivityResponse,
    MessageResponse, ErrorResponse
)
from auth import (
    create_user, authenticate_user, create_session, get_current_user,
    logout_session, SESSION_COOKIE_NAME
)
from sync import (
    process_sync_upload, get_sync_data, get_entity_by_id,
    soft_delete_entity, get_sync_stats
)
from activity import log_activity_event, get_user_activities, get_activity_summary
from logger import logger

# ============================================================================
# APPLICATION SETUP
# ============================================================================

app = FastAPI(
    title="Offline Sync API",
    description="Production-ready offline-first sync API with session-based auth",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# CORS configuration for browser-based clients
# In production, replace "*" with your actual frontend domain
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:8000"],
    allow_credentials=True,  # Required for cookies
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    """Initialize database on application startup."""
    logger.info("Starting Offline Sync API...")
    init_db()
    logger.info("Database initialized successfully")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on application shutdown."""
    logger.info("Shutting down Offline Sync API...")


# ============================================================================
# DEPENDENCY INJECTORS
# ============================================================================

def get_current_user_from_cookie(
    session_token: Optional[str] = Cookie(None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db)
) -> User:
    """
    Dependency to get current authenticated user from cookie.
    
    Args:
        session_token: Session token from cookie
        db: Database session
    
    Returns:
        Authenticated user
    
    Raises:
        HTTPException: If not authenticated
    """
    return get_current_user(db, session_token)


# ============================================================================
# HEALTH CHECK
# ============================================================================

@app.get("/", response_model=MessageResponse, tags=["Health"])
async def root():
    """API health check endpoint."""
    return {
        "message": "Offline Sync API is running",
        "detail": "Version 1.0.0"
    }


@app.get("/health", response_model=MessageResponse, tags=["Health"])
async def health_check():
    """Detailed health check with database connectivity."""
    try:
        # Test database connection
        db = next(get_db())
        db.execute("SELECT 1")
        db.close()
        
        return {
            "message": "healthy",
            "detail": "Database connection successful"
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed: {str(e)}"
        )


# ============================================================================
# AUTHENTICATION ENDPOINTS
# ============================================================================

@app.post("/api/auth/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED, tags=["Authentication"])
async def signup(
    signup_data: UserSignupRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Register a new user account.
    
    - **email**: Valid email address (unique)
    - **username**: Alphanumeric username (unique, 3-50 characters)
    - **password**: Strong password (min 8 chars, uppercase, lowercase, digit)
    """
    user = create_user(db, signup_data)
    
    # Log signup activity
    log_activity_event(
        db=db,
        user=user,
        action="signup",
        request=request
    )
    
    logger.info(f"User signup successful: {user.email}")
    
    return user


@app.post("/api/auth/login", response_model=MessageResponse, tags=["Authentication"])
async def login(
    login_data: UserLoginRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Authenticate user and create session.
    Sets HTTP-only cookie with session token.
    
    - **email**: User email
    - **password**: User password
    """
    user = authenticate_user(db, login_data)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    # Create session
    session = create_session(db, user, request)
    
    # Set HTTP-only cookie
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session.session_token,
        httponly=True,
        secure=False,  # Set to True in production with HTTPS
        samesite="lax",
        max_age=30 * 24 * 60 * 60  # 30 days
    )
    
    # Log login activity
    log_activity_event(
        db=db,
        user=user,
        action="login",
        metadata={"session_id": session.id},
        request=request
    )
    
    logger.info(f"User login successful: {user.email}")
    
    return {
        "message": "Login successful",
        "detail": f"Welcome back, {user.username}!"
    }


@app.post("/api/auth/logout", response_model=MessageResponse, tags=["Authentication"])
async def logout(
    response: Response,
    session_token: Optional[str] = Cookie(None, alias=SESSION_COOKIE_NAME),
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Logout user and invalidate session.
    Clears session cookie.
    """
    if session_token:
        logout_session(db, session_token)
    
    # Clear cookie
    response.delete_cookie(key=SESSION_COOKIE_NAME)
    
    # Log logout activity
    log_activity_event(
        db=db,
        user=current_user,
        action="logout"
    )
    
    logger.info(f"User logout: {current_user.email}")
    
    return {
        "message": "Logout successful",
        "detail": "Session invalidated"
    }


@app.get("/api/auth/me", response_model=UserResponse, tags=["Authentication"])
async def get_current_user_info(
    current_user: User = Depends(get_current_user_from_cookie)
):
    """
    Get current authenticated user information.
    Requires valid session cookie.
    """
    return current_user


# ============================================================================
# DEVICE MANAGEMENT ENDPOINTS
# ============================================================================

@app.post("/api/devices/register", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED, tags=["Devices"])
async def register_device(
    device_data: DeviceRegisterRequest,
    request: Request,
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Register a new device for the authenticated user.
    
    - **device_name**: Human-readable device name
    - **device_type**: Device type (mobile, desktop, tablet, etc.)
    - **device_uuid**: Unique device identifier (client-generated)
    """
    # Check if device already exists
    existing_device = db.query(Device).filter(
        Device.device_uuid == device_data.device_uuid
    ).first()
    
    if existing_device:
        # If device exists but belongs to same user, return it
        if existing_device.user_id == current_user.id:
            logger.info(f"Device already registered: {device_data.device_uuid}")
            return existing_device
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Device UUID already registered to another user"
            )
    
    # Create new device
    new_device = Device(
        user_id=current_user.id,
        device_name=device_data.device_name,
        device_type=device_data.device_type,
        device_uuid=device_data.device_uuid
    )
    
    db.add(new_device)
    db.commit()
    db.refresh(new_device)
    
    # Log device registration
    log_activity_event(
        db=db,
        user=current_user,
        action="device_registered",
        entity_type="device",
        entity_id=str(new_device.id),
        metadata={"device_name": device_data.device_name},
        request=request
    )
    
    logger.info(f"Device registered: {new_device.device_name} for user {current_user.id}")
    
    return new_device


@app.get("/api/devices", response_model=List[DeviceResponse], tags=["Devices"])
async def list_devices(
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    List all devices registered to the authenticated user.
    """
    devices = db.query(Device).filter(
        Device.user_id == current_user.id,
        Device.is_active == True
    ).order_by(Device.created_at.desc()).all()
    
    return devices


@app.delete("/api/devices/{device_id}", response_model=MessageResponse, tags=["Devices"])
async def delete_device(
    device_id: int,
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Deactivate a device (soft delete).
    """
    device = db.query(Device).filter(
        Device.id == device_id,
        Device.user_id == current_user.id
    ).first()
    
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found"
        )
    
    device.is_active = False
    db.commit()
    
    # Log device deletion
    log_activity_event(
        db=db,
        user=current_user,
        action="device_deleted",
        entity_type="device",
        entity_id=str(device_id)
    )
    
    logger.info(f"Device deactivated: {device_id} for user {current_user.id}")
    
    return {
        "message": "Device deactivated successfully",
        "detail": f"Device {device.device_name} has been removed"
    }


# ============================================================================
# SYNC ENDPOINTS
# ============================================================================

@app.post("/api/sync/upload", response_model=MessageResponse, tags=["Sync"])
async def sync_upload(
    sync_request: SyncUploadRequest,
    request: Request,
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Upload sync data from client to server.
    Implements last-write-wins conflict resolution based on timestamps.
    
    - **items**: List of sync data items
    - **device_uuid**: UUID of device performing the sync
    """
    created, updated, errors = process_sync_upload(
        db=db,
        user=current_user,
        items=sync_request.items,
        device_uuid=sync_request.device_uuid
    )
    
    # Log sync activity
    log_activity_event(
        db=db,
        user=current_user,
        action="sync_upload",
        metadata={
            "created": created,
            "updated": updated,
            "errors": len(errors),
            "total_items": len(sync_request.items)
        },
        request=request
    )
    
    detail = f"Created: {created}, Updated: {updated}"
    if errors:
        detail += f", Errors: {len(errors)}"
    
    return {
        "message": "Sync upload completed",
        "detail": detail
    }


@app.post("/api/sync/download", response_model=SyncDownloadResponse, tags=["Sync"])
async def sync_download(
    sync_request: SyncDownloadRequest,
    request: Request,
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Download sync data from server to client.
    
    - **since_timestamp**: Optional timestamp to get only new/updated items
    - **entity_types**: Optional list of entity types to filter
    """
    items, has_more = get_sync_data(
        db=db,
        user=current_user,
        since_timestamp=sync_request.since_timestamp,
        entity_types=sync_request.entity_types
    )
    
    # Log sync activity
    log_activity_event(
        db=db,
        user=current_user,
        action="sync_download",
        metadata={
            "item_count": len(items),
            "has_more": has_more,
            "since_timestamp": sync_request.since_timestamp.isoformat() if sync_request.since_timestamp else None
        },
        request=request
    )
    
    return {
        "items": items,
        "server_timestamp": datetime.utcnow(),
        "has_more": has_more
    }


@app.get("/api/sync/stats", response_model=dict, tags=["Sync"])
async def sync_statistics(
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Get sync statistics for the authenticated user.
    """
    stats = get_sync_stats(db, current_user)
    return stats


# ============================================================================
# ACTIVITY ENDPOINTS
# ============================================================================

@app.get("/api/activities", response_model=List[ActivityResponse], tags=["Activity"])
async def list_activities(
    action: Optional[str] = None,
    limit: int = 100,
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    List user activity history.
    
    - **action**: Optional filter by action type
    - **limit**: Maximum number of activities to return (default: 100)
    """
    activities = get_user_activities(
        db=db,
        user=current_user,
        action_filter=action,
        limit=limit
    )
    
    return activities


@app.get("/api/activities/summary", response_model=dict, tags=["Activity"])
async def activity_summary(
    days: int = 7,
    current_user: User = Depends(get_current_user_from_cookie),
    db: Session = Depends(get_db)
):
    """
    Get activity summary for the past N days.
    
    - **days**: Number of days to summarize (default: 7)
    """
    summary = get_activity_summary(db, current_user, days)
    return summary


# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Custom HTTP exception handler with logging."""
    logger.warning(f"HTTP {exc.status_code}: {exc.detail} - Path: {request.url.path}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Global exception handler for unhandled errors."""
    logger.error(f"Unhandled exception: {str(exc)} - Path: {request.url.path}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal server error",
            "detail": "An unexpected error occurred",
            "status_code": 500
        }
    )


# ============================================================================
# RUN APPLICATION
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    logger.info("Starting Offline Sync API server...")
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,  # Set to False in production
        log_level="info"
    )
