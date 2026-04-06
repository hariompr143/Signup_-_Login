"""
Authentication and authorization logic.
Handles user signup, login, session management, and password hashing.
"""

import bcrypt
from datetime import datetime, timedelta
from typing import Optional, Tuple
from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Request

from models import User, Session as SessionModel
from schemas import UserSignupRequest, UserLoginRequest, UserResponse
from logger import logger


# Session configuration
SESSION_EXPIRY_DAYS = 30
SESSION_COOKIE_NAME = "session_token"


def hash_password(password: str) -> str:
    """
    Hash a password using bcrypt.
    
    Args:
        password: Plain text password
    
    Returns:
        Hashed password as string
    """
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against its hash.
    
    Args:
        plain_password: Plain text password to verify
        hashed_password: Stored hashed password
    
    Returns:
        True if password matches, False otherwise
    """
    try:
        return bcrypt.checkpw(
            plain_password.encode('utf-8'),
            hashed_password.encode('utf-8')
        )
    except Exception as e:
        logger.error(f"Password verification error: {str(e)}")
        return False


def create_user(db: Session, signup_data: UserSignupRequest) -> User:
    """
    Create a new user account.
    
    Args:
        db: Database session
        signup_data: User signup data
    
    Returns:
        Created user object
    
    Raises:
        HTTPException: If email or username already exists
    """
    # Check if email already exists
    existing_user = db.query(User).filter(
        User.email == signup_data.email,
        User.is_deleted == False
    ).first()
    
    if existing_user:
        logger.warning(f"Signup attempt with existing email: {signup_data.email}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Check if username already exists
    existing_username = db.query(User).filter(
        User.username == signup_data.username,
        User.is_deleted == False
    ).first()
    
    if existing_username:
        logger.warning(f"Signup attempt with existing username: {signup_data.username}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already taken"
        )
    
    # Create new user
    hashed_pwd = hash_password(signup_data.password)
    new_user = User(
        email=signup_data.email,
        username=signup_data.username,
        hashed_password=hashed_pwd
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    logger.info(f"New user created: {new_user.email} (ID: {new_user.id})")
    return new_user


def authenticate_user(db: Session, login_data: UserLoginRequest) -> Optional[User]:
    """
    Authenticate user with email and password.
    
    Args:
        db: Database session
        login_data: Login credentials
    
    Returns:
        User object if authenticated, None otherwise
    """
    user = db.query(User).filter(
        User.email == login_data.email,
        User.is_deleted == False
    ).first()
    
    if not user:
        logger.warning(f"Login attempt with non-existent email: {login_data.email}")
        return None
    
    if not user.is_active:
        logger.warning(f"Login attempt for inactive user: {login_data.email}")
        return None
    
    if not verify_password(login_data.password, user.hashed_password):
        logger.warning(f"Failed login attempt for user: {login_data.email}")
        return None
    
    logger.info(f"User authenticated: {user.email} (ID: {user.id})")
    return user


def create_session(
    db: Session,
    user: User,
    request: Request,
    device_id: Optional[int] = None
) -> SessionModel:
    """
    Create a new session for authenticated user.
    
    Args:
        db: Database session
        user: Authenticated user
        request: FastAPI request object for extracting IP and user agent
        device_id: Optional device ID
    
    Returns:
        Created session object
    """
    session_token = SessionModel.generate_token()
    expires_at = datetime.utcnow() + timedelta(days=SESSION_EXPIRY_DAYS)
    
    # Extract request metadata
    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    
    new_session = SessionModel(
        user_id=user.id,
        session_token=session_token,
        expires_at=expires_at,
        device_id=device_id,
        ip_address=ip_address,
        user_agent=user_agent
    )
    
    db.add(new_session)
    db.commit()
    db.refresh(new_session)
    
    logger.info(f"Session created for user {user.id} (Session ID: {new_session.id})")
    return new_session


def get_session_from_token(db: Session, session_token: str) -> Optional[SessionModel]:
    """
    Retrieve and validate a session by its token.
    
    Args:
        db: Database session
        session_token: Session token from cookie
    
    Returns:
        Session object if valid, None otherwise
    """
    session = db.query(SessionModel).filter(
        SessionModel.session_token == session_token,
        SessionModel.is_active == True
    ).first()
    
    if not session:
        return None
    
    # Check if session has expired
    if session.expires_at < datetime.utcnow():
        logger.info(f"Expired session accessed: {session.id}")
        session.is_active = False
        db.commit()
        return None
    
    # Update last activity timestamp
    session.last_activity = datetime.utcnow()
    db.commit()
    
    return session


def get_current_user(db: Session, session_token: Optional[str]) -> User:
    """
    Get current authenticated user from session token.
    
    Args:
        db: Database session
        session_token: Session token from cookie
    
    Returns:
        Authenticated user object
    
    Raises:
        HTTPException: If not authenticated
    """
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    session = get_session_from_token(db, session_token)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session"
        )
    
    user = db.query(User).filter(
        User.id == session.user_id,
        User.is_active == True,
        User.is_deleted == False
    ).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive"
        )
    
    return user


def logout_session(db: Session, session_token: str) -> bool:
    """
    Invalidate a user session (logout).
    
    Args:
        db: Database session
        session_token: Session token to invalidate
    
    Returns:
        True if session was invalidated, False otherwise
    """
    session = db.query(SessionModel).filter(
        SessionModel.session_token == session_token
    ).first()
    
    if not session:
        return False
    
    session.is_active = False
    db.commit()
    
    logger.info(f"Session logged out: {session.id} (User: {session.user_id})")
    return True


def cleanup_expired_sessions(db: Session) -> int:
    """
    Clean up expired sessions (maintenance task).
    
    Args:
        db: Database session
    
    Returns:
        Number of sessions cleaned up
    """
    count = db.query(SessionModel).filter(
        SessionModel.expires_at < datetime.utcnow(),
        SessionModel.is_active == True
    ).update({"is_active": False})
    
    db.commit()
    
    if count > 0:
        logger.info(f"Cleaned up {count} expired sessions")
    
    return count
