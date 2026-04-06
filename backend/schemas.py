"""
Pydantic schemas for request/response validation.
Provides type safety and automatic documentation for FastAPI endpoints.
"""

from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime
import re


# ============================================================================
# USER SCHEMAS
# ============================================================================

class UserSignupRequest(BaseModel):
    """Request schema for user signup."""
    email: EmailStr = Field(..., description="User email address")
    username: str = Field(..., min_length=3, max_length=50, description="Username")
    password: str = Field(..., min_length=8, max_length=100, description="Password")
    
    @validator('username')
    def validate_username(cls, v):
        """Ensure username contains only alphanumeric characters and underscores."""
        if not re.match(r'^[a-zA-Z0-9_]+$', v):
            raise ValueError('Username must contain only letters, numbers, and underscores')
        return v
    
    @validator('password')
    def validate_password(cls, v):
        """Enforce password strength requirements."""
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
        return v


class UserLoginRequest(BaseModel):
    """Request schema for user login."""
    email: EmailStr = Field(..., description="User email address")
    password: str = Field(..., description="Password")


class UserResponse(BaseModel):
    """Response schema for user data."""
    id: int
    email: str
    username: str
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============================================================================
# DEVICE SCHEMAS
# ============================================================================

class DeviceRegisterRequest(BaseModel):
    """Request schema for device registration."""
    device_name: str = Field(..., min_length=1, max_length=255, description="Device name")
    device_type: Optional[str] = Field(None, description="Device type (mobile, desktop, etc.)")
    device_uuid: str = Field(..., description="Unique device identifier")


class DeviceResponse(BaseModel):
    """Response schema for device data."""
    id: int
    device_name: str
    device_type: Optional[str]
    device_uuid: str
    is_approved: bool
    can_sync: bool
    is_active: bool
    created_at: datetime
    last_sync_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# ============================================================================
# SYNC SCHEMAS
# ============================================================================

class SyncDataItem(BaseModel):
    """Single sync data item for upload."""
    entity_type: str = Field(..., description="Type of entity (e.g., 'note', 'task')")
    entity_id: str = Field(..., description="Client-generated entity UUID")
    data: Dict[str, Any] = Field(..., description="Entity data as JSON")
    client_timestamp: datetime = Field(..., description="Client-side timestamp")
    is_deleted: bool = Field(default=False, description="Soft delete flag")


class SyncUploadRequest(BaseModel):
    """Request schema for uploading sync data."""
    items: List[SyncDataItem] = Field(..., description="List of items to sync")
    device_uuid: str = Field(..., description="Device UUID performing the sync")


class SyncDataResponse(BaseModel):
    """Response schema for sync data."""
    id: int
    entity_type: str
    entity_id: str
    data: Dict[str, Any]
    client_timestamp: datetime
    server_timestamp: datetime
    is_deleted: bool
    version: int
    
    class Config:
        from_attributes = True


class SyncDownloadRequest(BaseModel):
    """Request schema for downloading sync data."""
    since_timestamp: Optional[datetime] = Field(None, description="Download changes since this timestamp")
    entity_types: Optional[List[str]] = Field(None, description="Filter by entity types")


class SyncDownloadResponse(BaseModel):
    """Response schema for sync download."""
    items: List[SyncDataResponse]
    server_timestamp: datetime
    has_more: bool = Field(default=False, description="More data available")


# ============================================================================
# ACTIVITY SCHEMAS
# ============================================================================

class ActivityCreateRequest(BaseModel):
    """Request schema for creating activity events."""
    action: str = Field(..., description="Action performed")
    entity_type: Optional[str] = Field(None, description="Entity type involved")
    entity_id: Optional[str] = Field(None, description="Entity ID involved")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


class ActivityResponse(BaseModel):
    """Response schema for activity events."""
    id: int
    action: str
    entity_type: Optional[str]
    entity_id: Optional[str]
    metadata: Optional[Dict[str, Any]]
    created_at: datetime
    
    class Config:
        from_attributes = True


# ============================================================================
# COMMON SCHEMAS
# ============================================================================

class MessageResponse(BaseModel):
    """Generic message response."""
    message: str
    detail: Optional[str] = None


class ErrorResponse(BaseModel):
    """Error response schema."""
    error: str
    detail: Optional[str] = None
    status_code: int
