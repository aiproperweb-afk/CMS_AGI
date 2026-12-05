# Development Setup Guide (Host-Native, No Docker)

Docker and containers are strictly prohibited. All services run directly on the host OS.

## Prerequisites

- Python 3.11+
- Node.js 20+ and npm
- MongoDB Atlas cluster URI (`mongodb+srv://...`)

## Windows PowerShell Setup

```powershell
# From CMS_AGI root
.\scripts\setup.ps1

# Edit backend\.env with your MongoDB Atlas URI and JWT_SECRET
# Initialize collections and indexes
cd backend
.\.venv\Scripts\python.exe scripts\initialize_database.py

# Start backend (port 8000) and frontend (port 3000) in separate terminals
..\scripts\start-backend.ps1
..\scripts\start-frontend.ps1
```

## Linux / macOS Setup

```bash
# From CMS_AGI root
chmod +x scripts/setup.sh
./scripts/setup.sh

# Edit backend/.env with your MongoDB Atlas URI and JWT_SECRET
cd backend
./.venv/bin/python scripts/initialize_database.py

# Start backend
./.venv/bin/python run.py

# In another terminal, start frontend
cd ../frontend
npm run dev
```

## Running Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests -v
```
