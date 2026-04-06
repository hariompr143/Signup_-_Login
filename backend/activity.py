"""
User activity tracking and event logging.
Implements append-only event stream for audit trails.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from fastapi import Request

from models import Activity, User
from schemas import ActivityCreateRequest, ActivityResponse
from logger import logger


def log_activity_event(
    db: Session,
    user: User,
    action: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    request: Optional[Request] = None
) -> Activity:
    """
    Log a user activity event (append-only).
    
    Args:
        db: Database session
        user: User performing the action
        action: Action type (e.g., "login", "sync", "create_note")
        entity_type: Optional entity type involved
        entity_id: Optional entity ID involved
        metadata: Optional additional metadata
        request: Optional request object for IP and user agent
    
    Returns:
        Created activity object
    """
    # Extract request metadata if available
    ip_address = None
    user_agent = None
    
    if request:
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent")
    
    # Create activity event
    activity = Activity(
        user_id=user.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata=metadata,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    db.add(activity)
    db.commit()
    db.refresh(activity)
    
    logger.info(
        f"Activity logged: {action} by user {user.id} "
        f"(entity: {entity_type}/{entity_id})"
    )
    
    return activity


def get_user_activities(
    db: Session,
    user: User,
    action_filter: Optional[str] = None,
    since: Optional[datetime] = None,
    limit: int = 100
) -> List[Activity]:
    """
    Retrieve user activity history.
    
    Args:
        db: Database session
        user: User whose activities to retrieve
        action_filter: Filter by specific action type
        since: Only get activities after this timestamp
        limit: Maximum number of activities to return
    
    Returns:
        List of activity objects
    """
    query = db.query(Activity).filter(Activity.user_id == user.id)
    
    if action_filter:
        query = query.filter(Activity.action == action_filter)
    
    if since:
        query = query.filter(Activity.created_at > since)
    
    activities = query.order_by(Activity.created_at.desc()).limit(limit).all()
    
    logger.info(f"Retrieved {len(activities)} activities for user {user.id}")
    
    return activities


def get_activity_summary(
    db: Session,
    user: User,
    days: int = 7
) -> Dict[str, Any]:
    """
    Get activity summary for the past N days.
    
    Args:
        db: Database session
        user: User to get summary for
        days: Number of days to summarize
    
    Returns:
        Dictionary with activity summary
    """
    since = datetime.utcnow() - timedelta(days=days)
    
    # Total activities
    total = db.query(Activity).filter(
        Activity.user_id == user.id,
        Activity.created_at >= since
    ).count()
    
    # Action breakdown
    action_counts = db.query(
        Activity.action,
        db.func.count(Activity.id)
    ).filter(
        Activity.user_id == user.id,
        Activity.created_at >= since
    ).group_by(Activity.action).all()
    
    action_breakdown = {action: count for action, count in action_counts}
    
    # Most recent activity
    recent = db.query(Activity).filter(
        Activity.user_id == user.id
    ).order_by(Activity.created_at.desc()).first()
    
    recent_activity = None
    if recent:
        recent_activity = {
            "action": recent.action,
            "timestamp": recent.created_at
        }
    
    return {
        "days": days,
        "total_activities": total,
        "action_breakdown": action_breakdown,
        "most_recent_activity": recent_activity
    }


def cleanup_old_activities(
    db: Session,
    retention_days: int = 90
) -> int:
    """
    Clean up old activity records (for GDPR compliance or storage management).
    
    Args:
        db: Database session
        retention_days: Keep activities newer than this many days
    
    Returns:
        Number of activities deleted
    """
    cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
    
    count = db.query(Activity).filter(
        Activity.created_at < cutoff_date
    ).delete()
    
    db.commit()
    
    if count > 0:
        logger.info(f"Cleaned up {count} old activity records (older than {retention_days} days)")
    
    return count
