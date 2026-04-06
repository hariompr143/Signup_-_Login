"""
SQLAlchemy ORM models for the offline sync application.
Implements users, sessions, devices, sync data, and activity events.
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, JSON, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import secrets


class User(Base):
    """
    User model with soft delete support.
    Stores authentication credentials and user metadata.
    """
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    
    # Soft delete pattern
    is_active = Column(Boolean, default=True, nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    devices = relationship("Device", back_populates="user", cascade="all, delete-orphan")
    sync_data = relationship("SyncData", back_populates="user", cascade="all, delete-orphan")
    activities = relationship("Activity", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, username={self.username})>"


class Session(Base):
    """
    User session model for cookie-based authentication.
    Each session has a unique token stored in HTTP-only cookies.
    """
    __tablename__ = "sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_token = Column(String(255), unique=True, nullable=False, index=True)
    
    # Session expiry and validation
    is_active = Column(Boolean, default=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    
    # Device and IP tracking for security
    device_id = Column(Integer, ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    ip_address = Column(String(45), nullable=True)  # Supports IPv6
    user_agent = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_activity = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="sessions")
    device = relationship("Device", back_populates="sessions")
    
    @staticmethod
    def generate_token() -> str:
        """Generate a cryptographically secure session token."""
        return secrets.token_urlsafe(32)
    
    def __repr__(self):
        return f"<Session(id={self.id}, user_id={self.user_id}, active={self.is_active})>"


class Device(Base):
    """
    Registered devices for each user.
    Supports multi-device sync and device-level permissions.
    """
    __tablename__ = "devices"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Device identification
    device_name = Column(String(255), nullable=False)
    device_type = Column(String(50), nullable=True)  # mobile, desktop, tablet, etc.
    device_uuid = Column(String(255), unique=True, nullable=False, index=True)
    
    # Device permissions
    is_approved = Column(Boolean, default=True, nullable=False)
    can_sync = Column(Boolean, default=True, nullable=False)
    
    # Soft delete
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="devices")
    sessions = relationship("Session", back_populates="device")
    
    def __repr__(self):
        return f"<Device(id={self.id}, name={self.device_name}, user_id={self.user_id})>"


class SyncData(Base):
    """
    Generic sync data table using timestamp-based conflict resolution.
    Implements last-write-wins strategy for offline-first sync.
    """
    __tablename__ = "sync_data"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Data identification and categorization
    entity_type = Column(String(100), nullable=False, index=True)  # e.g., "note", "task", "document"
    entity_id = Column(String(255), nullable=False, index=True)  # Client-generated UUID
    
    # JSON payload for flexible data structure
    data = Column(JSON, nullable=False)
    
    # Conflict resolution timestamps
    client_timestamp = Column(DateTime(timezone=True), nullable=False)
    server_timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Soft delete and versioning
    is_deleted = Column(Boolean, default=False, nullable=False)
    version = Column(Integer, default=1, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="sync_data")
    
    # Composite index for efficient querying
    __table_args__ = (
        Index('idx_user_entity', 'user_id', 'entity_type', 'entity_id'),
        Index('idx_sync_timestamps', 'user_id', 'server_timestamp'),
    )
    
    def __repr__(self):
        return f"<SyncData(id={self.id}, entity_type={self.entity_type}, entity_id={self.entity_id})>"


class Activity(Base):
    """
    Append-only activity event log.
    Records all user actions for audit trails and analytics.
    Never updated or deleted - immutable event stream.
    """
    __tablename__ = "activities"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    
    # Activity details
    action = Column(String(100), nullable=False, index=True)  # e.g., "login", "sync", "create_note"
    entity_type = Column(String(100), nullable=True)
    entity_id = Column(String(255), nullable=True)
    
    # Flexible metadata storage
    # metadata = Column(JSON, nullable=True)
    Activity_metadata = Column("metadata", JSON, nullable=True)
    
    # Request context
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    
    # Immutable timestamp
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    
    # Relationships
    user = relationship("User", back_populates="activities")
    
    # Index for time-based queries
    __table_args__ = (
        Index('idx_activity_user_time', 'user_id', 'created_at'),
        Index('idx_activity_action', 'action', 'created_at'),
    )
    
    def __repr__(self):
        return f"<Activity(id={self.id}, user_id={self.user_id}, action={self.action})>"
