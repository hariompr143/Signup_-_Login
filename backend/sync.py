"""
Timestamp-based sync logic for offline-first architecture.
Implements last-write-wins conflict resolution strategy.
"""

from typing import List, Optional, Tuple
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from models import SyncData, Device, User
from schemas import SyncDataItem, SyncDataResponse
from logger import logger


def process_sync_upload(
    db: Session,
    user: User,
    items: List[SyncDataItem],
    device_uuid: str
) -> Tuple[int, int, List[str]]:
    """
    Process sync data upload from client.
    Implements last-write-wins conflict resolution based on timestamps.
    
    Args:
        db: Database session
        user: Authenticated user
        items: List of sync data items to process
        device_uuid: Device UUID performing the sync
    
    Returns:
        Tuple of (created_count, updated_count, error_messages)
    """
    # Verify device belongs to user
    device = db.query(Device).filter(
        Device.device_uuid == device_uuid,
        Device.user_id == user.id,
        Device.is_active == True
    ).first()
    
    if not device:
        logger.warning(f"Sync attempt with unregistered device: {device_uuid} for user {user.id}")
        return (0, 0, ["Device not registered or inactive"])
    
    if not device.can_sync:
        logger.warning(f"Sync attempt with unauthorized device: {device_uuid} for user {user.id}")
        return (0, 0, ["Device not authorized to sync"])
    
    created_count = 0
    updated_count = 0
    errors = []
    
    for item in items:
        try:
            # Check if entity already exists
            existing = db.query(SyncData).filter(
                SyncData.user_id == user.id,
                SyncData.entity_type == item.entity_type,
                SyncData.entity_id == item.entity_id
            ).first()
            
            if existing:
                # Last-write-wins: only update if client timestamp is newer
                if item.client_timestamp > existing.client_timestamp:
                    existing.data = item.data
                    existing.client_timestamp = item.client_timestamp
                    existing.server_timestamp = datetime.utcnow()
                    existing.is_deleted = item.is_deleted
                    existing.version += 1
                    updated_count += 1
                    
                    logger.info(
                        f"Sync data updated: {item.entity_type}/{item.entity_id} "
                        f"(User: {user.id}, Version: {existing.version})"
                    )
                else:
                    logger.debug(
                        f"Sync data skipped (older timestamp): {item.entity_type}/{item.entity_id} "
                        f"(User: {user.id})"
                    )
            else:
                # Create new sync data entry
                new_sync_data = SyncData(
                    user_id=user.id,
                    entity_type=item.entity_type,
                    entity_id=item.entity_id,
                    data=item.data,
                    client_timestamp=item.client_timestamp,
                    is_deleted=item.is_deleted
                )
                db.add(new_sync_data)
                created_count += 1
                
                logger.info(
                    f"Sync data created: {item.entity_type}/{item.entity_id} "
                    f"(User: {user.id})"
                )
        
        except Exception as e:
            error_msg = f"Error processing {item.entity_type}/{item.entity_id}: {str(e)}"
            errors.append(error_msg)
            logger.error(error_msg)
            continue
    
    # Update device last sync timestamp
    device.last_sync_at = datetime.utcnow()
    
    # Commit all changes
    try:
        db.commit()
        logger.info(
            f"Sync upload completed for user {user.id}: "
            f"{created_count} created, {updated_count} updated, {len(errors)} errors"
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to commit sync upload: {str(e)}")
        raise
    
    return (created_count, updated_count, errors)


def get_sync_data(
    db: Session,
    user: User,
    since_timestamp: Optional[datetime] = None,
    entity_types: Optional[List[str]] = None,
    limit: int = 1000
) -> Tuple[List[SyncData], bool]:
    """
    Retrieve sync data for download to client.
    
    Args:
        db: Database session
        user: Authenticated user
        since_timestamp: Only get data modified after this timestamp
        entity_types: Filter by specific entity types
        limit: Maximum number of items to return
    
    Returns:
        Tuple of (sync_data_list, has_more)
    """
    query = db.query(SyncData).filter(
        SyncData.user_id == user.id
    )
    
    # Filter by timestamp if provided
    if since_timestamp:
        query = query.filter(SyncData.server_timestamp > since_timestamp)
    
    # Filter by entity types if provided
    if entity_types:
        query = query.filter(SyncData.entity_type.in_(entity_types))
    
    # Order by server timestamp for consistent pagination
    query = query.order_by(SyncData.server_timestamp.asc())
    
    # Get one extra item to check if there's more data
    items = query.limit(limit + 1).all()
    
    has_more = len(items) > limit
    if has_more:
        items = items[:limit]
    
    logger.info(
        f"Sync download for user {user.id}: {len(items)} items "
        f"(has_more: {has_more}, since: {since_timestamp})"
    )
    
    return (items, has_more)


def get_entity_by_id(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: str
) -> Optional[SyncData]:
    """
    Retrieve a specific entity by type and ID.
    
    Args:
        db: Database session
        user: Authenticated user
        entity_type: Type of entity
        entity_id: Entity ID
    
    Returns:
        SyncData object if found, None otherwise
    """
    return db.query(SyncData).filter(
        SyncData.user_id == user.id,
        SyncData.entity_type == entity_type,
        SyncData.entity_id == entity_id,
        SyncData.is_deleted == False
    ).first()


def soft_delete_entity(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: str
) -> bool:
    """
    Soft delete an entity.
    
    Args:
        db: Database session
        user: Authenticated user
        entity_type: Type of entity
        entity_id: Entity ID
    
    Returns:
        True if deleted, False if not found
    """
    entity = get_entity_by_id(db, user, entity_type, entity_id)
    
    if not entity:
        return False
    
    entity.is_deleted = True
    entity.server_timestamp = datetime.utcnow()
    entity.version += 1
    
    db.commit()
    
    logger.info(
        f"Entity soft deleted: {entity_type}/{entity_id} "
        f"(User: {user.id}, Version: {entity.version})"
    )
    
    return True


def get_sync_stats(db: Session, user: User) -> dict:
    """
    Get sync statistics for a user.
    
    Args:
        db: Database session
        user: Authenticated user
    
    Returns:
        Dictionary with sync statistics
    """
    total_entities = db.query(SyncData).filter(
        SyncData.user_id == user.id,
        SyncData.is_deleted == False
    ).count()
    
    deleted_entities = db.query(SyncData).filter(
        SyncData.user_id == user.id,
        SyncData.is_deleted == True
    ).count()
    
    # Get latest sync timestamp
    latest_sync = db.query(SyncData.server_timestamp).filter(
        SyncData.user_id == user.id
    ).order_by(SyncData.server_timestamp.desc()).first()
    
    latest_timestamp = latest_sync[0] if latest_sync else None
    
    # Get entity type breakdown
    entity_types = db.query(
        SyncData.entity_type,
        db.func.count(SyncData.id)
    ).filter(
        SyncData.user_id == user.id,
        SyncData.is_deleted == False
    ).group_by(SyncData.entity_type).all()
    
    type_breakdown = {et: count for et, count in entity_types}
    
    return {
        "total_entities": total_entities,
        "deleted_entities": deleted_entities,
        "latest_sync_timestamp": latest_timestamp,
        "entity_type_breakdown": type_breakdown
    }
