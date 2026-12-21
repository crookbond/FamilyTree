# Family Tree - Quick Start Guide

## Prerequisites Checklist

- [ ] Python 3.9+ installed
- [ ] Node.js 18+ installed
- [ ] Neo4j running (Desktop, Aura, or Docker)

## 5-Minute Setup

### 1. Start Neo4j Database

**Option A: Neo4j Desktop**
- Download from https://neo4j.com/download
- Create new database with password: `password`
- Click "Start"

**Option B: Neo4j Aura (Cloud)**
- Sign up at https://neo4j.com/cloud/aura
- Create free instance
- Update `backend/.env` with connection details

### 2. Start Backend

Open PowerShell:
```powershell
cd C:\path\to\FamilyTree
.\start-backend.ps1
```

Wait for:
- ✓ Database initialization complete
- ✓ Server running on http://localhost:5000

### 3. Start Frontend

Open NEW PowerShell window:
```powershell
cd C:\path\to\FamilyTree
.\start-frontend.ps1
```

Wait for:
- ✓ Server available at http://localhost:3000

### 4. Open Browser

Navigate to: **http://localhost:3000**

## What Happens on First Run?

### Backend Initialization
1. Creates Python virtual environment
2. Installs dependencies (Flask, Neo4j driver, etc.)
3. **Connects to Neo4j database**
4. **Creates database constraints** (ensures data integrity)
5. **Creates indexes** (improves performance)
6. **Asks if you want sample data** (optional test family)
7. Starts Flask server with detailed logging

### Frontend Initialization
1. Installs npm packages (React, Vite, etc.)
2. Starts development server

## Quick Test

Once both servers are running, test the API:

### Browser Test
- Open: http://localhost:5000/api/health
- Should see: `{"status":"healthy"}`

### Get All Persons
- Open: http://localhost:5000/api/persons
- Should see JSON array (empty or with sample data)

## Files Created

### Scripts
- `start-backend.ps1` - Start backend with auto-init
- `start-frontend.ps1` - Start frontend dev server
- `backend/init_db.py` - Database initialization script
- `backend/init-db-only.ps1` - Run DB init without starting server

### Configuration
- `backend/app.py` - Enhanced with comprehensive logging
- `frontend/.env` - Configured API URL

### Documentation
- `START-HERE.md` - Complete setup guide
- `QUICK-START.md` - This file

## Database Schema

The initialization creates:

### Constraints (Data Integrity)
- Person.id (unique)
- User.id (unique)
- User.email (unique)
- ParentClaim.id (unique)

### Indexes (Performance)
- Person: firstName, lastName, birthday, claimedBy
- User: email
- ParentClaim: status, targetId

## Common Issues

### "Could not connect to Neo4j"
- Make sure Neo4j is running
- Check http://localhost:7474 in browser
- Verify credentials in `backend/.env`

### "Port already in use"
- Backend (5000): Check for other Flask apps
- Frontend (3000): Check for other React apps
- Kill process: `Get-Process -Id (Get-NetTCPConnection -LocalPort 5000).OwningProcess | Stop-Process`

### "Module not found"
- Delete `backend/venv` folder
- Run `start-backend.ps1` again

## Logging Features

The backend logs everything:
- HTTP method, path, headers
- Request body (JSON)
- Response status
- Request duration
- All errors with stack traces

Perfect for debugging and testing!

## Next Steps

1. Register a user account
2. Create your person profile
3. Add family members
4. Build your family tree
5. Explore relationships (parents, children, siblings, etc.)

## Support

- Full documentation: `START-HERE.md`
- Database issues: Check Neo4j Browser at http://localhost:7474
- API reference: See README.md for all endpoints
