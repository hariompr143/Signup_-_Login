# Offline Sync App

A production-ready offline-first sync application with session-based authentication, timestamp-based conflict resolution, and comprehensive activity logging.

## 🚀 Features

### Backend
- **FastAPI** - Modern, high-performance Python web framework
- **PostgreSQL** - Robust cloud database with SQLAlchemy ORM
- **Session-based Authentication** - HTTP-only cookie security
- **Offline-First Architecture** - Last-write-wins conflict resolution
- **Multi-Device Support** - Device registration and permission control
- **Activity Logging** - Append-only event stream for audit trails
- **File Logging** - Rotating file handler with detailed logs
- **Soft Delete Pattern** - Data preservation with recovery options

### Frontend
- **Vanilla JavaScript** - No framework dependencies
- **Modern UI** - Clean, responsive design
- **Cookie-based Sessions** - Secure authentication
- **Form Validation** - Client and server-side validation
- **Error Handling** - User-friendly error messages

## 📁 Project Structure

```
offline_sync_app/
│
├── backend/
│   ├── main.py              # FastAPI application entry point
│   ├── database.py          # Database configuration and session management
│   ├── models.py            # SQLAlchemy ORM models
│   ├── schemas.py           # Pydantic validation schemas
│   ├── auth.py              # Authentication logic
│   ├── sync.py              # Sync engine with conflict resolution
│   ├── activity.py          # Activity event logging
│   ├── logger.py            # Centralized logging configuration
│   ├── requirements.txt     # Python dependencies
│   └── logs/
│       └── app.log          # Application logs
│
├── frontend/
│   ├── signup.html          # User registration page
│   └── login.html           # User login page
│
└── README.md                # This file
```

## 🛠️ Installation & Setup

### Prerequisites
- Python 3.9 or higher
- PostgreSQL 12 or higher
- pip (Python package manager)

### Step 1: Clone or Extract Project

```bash
cd offline_sync_app
```

### Step 2: Set Up PostgreSQL Database

Create a PostgreSQL database:

```sql
CREATE DATABASE offline_sync_db;
```

**Optional**: Create a dedicated user:

```sql
CREATE USER sync_user WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE offline_sync_db TO sync_user;
```

### Step 3: Configure Environment Variables

Create a `.env` file in the `backend/` directory:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/offline_sync_db
```

Adjust the connection string based on your PostgreSQL configuration:
- Replace `postgres:postgres` with `username:password`
- Replace `localhost:5432` with your host and port
- Replace `offline_sync_db` with your database name

### Step 4: Install Python Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### Step 5: Run the Backend Server

```bash
python main.py
```

The server will start at `http://localhost:8000`

You can access:
- **API Documentation**: http://localhost:8000/api/docs
- **Alternative Docs**: http://localhost:8000/api/redoc

### Step 6: Open Frontend

Open the HTML files in your browser:

```bash
cd ../frontend
# Open signup.html in your browser
# Or use a simple HTTP server:
python -m http.server 3000
```

Then navigate to:
- **Signup**: http://localhost:3000/signup.html
- **Login**: http://localhost:3000/login.html

## 🧪 Testing the Application

### 1. User Signup

1. Open `signup.html`
2. Fill in:
   - Email: `test@example.com`
   - Username: `testuser`
   - Password: `Test1234` (must meet requirements)
3. Click "Create Account"
4. You'll be redirected to login page

### 2. User Login

1. Open `login.html`
2. Enter your credentials
3. Click "Sign In"
4. Session cookie will be set automatically

### 3. API Testing (Using curl or Postman)

**Check Health:**
```bash
curl http://localhost:8000/health
```

**Get Current User (requires login):**
```bash
curl -X GET http://localhost:8000/api/auth/me \
  --cookie "session_token=YOUR_SESSION_TOKEN"
```

**Register Device:**
```bash
curl -X POST http://localhost:8000/api/devices/register \
  -H "Content-Type: application/json" \
  -d '{
    "device_name": "My Laptop",
    "device_type": "desktop",
    "device_uuid": "550e8400-e29b-41d4-a716-446655440000"
  }' \
  --cookie "session_token=YOUR_SESSION_TOKEN"
```

**Sync Upload:**
```bash
curl -X POST http://localhost:8000/api/sync/upload \
  -H "Content-Type: application/json" \
  -d '{
    "device_uuid": "550e8400-e29b-41d4-a716-446655440000",
    "items": [
      {
        "entity_type": "note",
        "entity_id": "note-123",
        "data": {"title": "My Note", "content": "Hello World"},
        "client_timestamp": "2026-02-10T12:00:00Z",
        "is_deleted": false
      }
    ]
  }' \
  --cookie "session_token=YOUR_SESSION_TOKEN"
```

**Sync Download:**
```bash
curl -X POST http://localhost:8000/api/sync/download \
  -H "Content-Type: application/json" \
  -d '{}' \
  --cookie "session_token=YOUR_SESSION_TOKEN"
```

## 📊 Database Schema

### Users Table
- User accounts with email/username/password
- Soft delete support
- Timestamps (created, updated, deleted)

### Sessions Table
- Session tokens for authentication
- Expiration tracking
- Device and IP association

### Devices Table
- Multi-device support per user
- Approval and sync permissions
- Last sync timestamp tracking

### Sync Data Table
- Generic JSON storage for any entity type
- Timestamp-based conflict resolution
- Soft delete with versioning

### Activities Table
- Append-only event log
- Immutable audit trail
- Metadata and context storage

## 🔒 Security Features

1. **Password Hashing** - bcrypt with salt
2. **HTTP-Only Cookies** - XSS protection
3. **CORS Configuration** - Controlled origin access
4. **Session Expiry** - 30-day maximum
5. **Input Validation** - Pydantic schemas
6. **SQL Injection Prevention** - SQLAlchemy ORM
7. **Soft Deletes** - Data recovery options

## 🔄 Sync Strategy

The application implements **last-write-wins** conflict resolution:

1. Client uploads data with `client_timestamp`
2. Server compares with existing `client_timestamp`
3. If newer, server updates data and increments version
4. If older, server ignores the update
5. Client downloads changes with `server_timestamp` filter

## 📝 Logging

Logs are stored in `backend/logs/app.log` with rotation:
- **Max size**: 10MB per file
- **Backup count**: 5 files
- **Format**: Timestamp, level, function, line number, message

## 🚀 Production Deployment

### Environment Variables

```env
DATABASE_URL=postgresql://user:password@host:port/database
```

### Security Checklist

- [ ] Set `secure=True` for cookies (HTTPS only)
- [ ] Configure proper CORS origins
- [ ] Use environment variables for secrets
- [ ] Enable SSL/TLS for PostgreSQL
- [ ] Set up database backups
- [ ] Configure firewall rules
- [ ] Use reverse proxy (nginx/caddy)
- [ ] Set up monitoring and alerting

### Docker Deployment (Optional)

Create a `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## 🤝 Contributing

This is a production-ready template. Feel free to:
- Add more entity types
- Implement WebSocket for real-time sync
- Add user profiles and settings
- Build a comprehensive dashboard
- Add more granular permissions

## 📄 License

This project is provided as-is for educational and portfolio purposes.

## 💡 Interview Talking Points

When presenting this project:

1. **Architecture**: Offline-first design with conflict resolution
2. **Security**: Session-based auth with HTTP-only cookies
3. **Scalability**: PostgreSQL with proper indexing
4. **Maintainability**: Clean separation of concerns
5. **Observability**: Comprehensive logging and activity tracking
6. **Data Integrity**: Soft deletes and versioning
7. **API Design**: RESTful with OpenAPI documentation
8. **Frontend**: Progressive enhancement and error handling

## 🔧 Troubleshooting

### Database Connection Error

**Error**: `could not connect to server`

**Solution**:
1. Verify PostgreSQL is running: `pg_isready`
2. Check connection string in `.env`
3. Ensure database exists: `psql -l`

### CORS Error in Browser

**Error**: `No 'Access-Control-Allow-Origin' header`

**Solution**:
1. Add your frontend URL to `allow_origins` in `main.py`
2. Ensure `credentials: 'include'` in fetch requests
3. Verify CORS middleware is configured

### Session Cookie Not Set

**Error**: Session not persisting

**Solution**:
1. Check `credentials: 'include'` in frontend
2. Verify CORS `allow_credentials=True`
3. Use same domain for frontend and backend (or proper CORS setup)

## 📚 Next Steps

1. **Build Dashboard**: Create a data visualization dashboard
2. **Mobile App**: Develop native mobile clients
3. **Real-time Sync**: Implement WebSocket for live updates
4. **Conflict UI**: Show conflict resolution UI to users
5. **Backup/Restore**: Add data export/import functionality
6. **Analytics**: Add usage analytics and reporting

---

**Built with ❤️ for production use**
