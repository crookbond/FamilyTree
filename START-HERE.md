# Family Tree Application - Quick Start Guide

## Prerequisites

Before starting, ensure you have:
- ✅ Python 3.9+ installed ([python.org](https://python.org))
- ✅ Node.js 18+ installed ([nodejs.org](https://nodejs.org))
- ✅ Neo4j database running (see options below)

## Neo4j Setup (Choose One Option)

### Option 1: Neo4j Desktop (Recommended for Development)
1. Download from [neo4j.com/download](https://neo4j.com/download/)
2. Create a new database
3. Set password to: `password` (or update `backend/.env`)
4. Start the database
5. Note the bolt URL (usually `bolt://localhost:7687`)

**Note:** The application automatically creates a database called `familytree` on first run!

### Option 2: Neo4j Aura (Cloud - Free Tier)
1. Sign up at [neo4j.com/cloud/aura](https://neo4j.com/cloud/aura)
2. Create a free instance
3. Update `backend/.env` with your connection details

### Option 3: Neo4j Docker (If Docker is Available)
```bash
docker run --name neo4j -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:latest
```

## Starting the Application

### Step 1: Start the Backend (First Terminal)

Open PowerShell and run:

```powershell
cd "C:\path\to\FamilyTree"
.\start-backend.ps1
```

**Expected Output:**
- Virtual environment activation
- **Database initialization** (creates constraints, indexes, and optionally sample data)
- Flask application initializing
- Server running on http://localhost:5000
- **Detailed logging enabled** - you'll see all API requests and responses

**Note:** The first time you run this, it will ask if you want to create sample data. Type 'y' to create a test family or 'n' to skip.

### Step 2: Start the Frontend (Second Terminal)

Open a NEW PowerShell window and run:

```powershell
cd "C:\path\to\FamilyTree"
.\start-frontend.ps1
```

**Expected Output:**
- Vite server starting
- Frontend available at http://localhost:3000

## Access the Application

Open your browser and navigate to:
**http://localhost:3000**

## Testing the API

The backend has logging enabled. You can test the API endpoints:

### Health Check
```bash
curl http://localhost:5000/api/health
```

### Get All Persons
```bash
curl http://localhost:5000/api/persons
```

### Create a Person (Example)
```bash
curl -X POST http://localhost:5000/api/persons \
  -H "Content-Type: application/json" \
  -d '{
    "firstName": "John",
    "lastName": "Doe",
    "birthday": "1990-01-15",
    "gender": "Male"
  }'
```

## Logging

✅ **Backend logging is ENABLED**

You will see detailed logs for:
- Incoming requests (method, path, headers, body)
- Response status codes
- Request duration timing
- Any errors or exceptions

Example log output:
```
2025-11-16 14:30:45 - __main__ - INFO - === Incoming Request ===
2025-11-16 14:30:45 - __main__ - INFO - Method: GET
2025-11-16 14:30:45 - __main__ - INFO - Path: /api/persons
2025-11-16 14:30:45 - __main__ - INFO - === Outgoing Response ===
2025-11-16 14:30:45 - __main__ - INFO - Status: 200 OK
2025-11-16 14:30:45 - __main__ - INFO - Duration: 0.042s
```

## Database Initialization

The backend startup script automatically initializes the database. It will:

1. **Test the Neo4j connection** - Verify connectivity and credentials
2. **Create constraints** - Ensure data integrity (unique IDs, emails, etc.)
3. **Create indexes** - Improve query performance
4. **Display statistics** - Show current node and relationship counts
5. **Optional sample data** - Create a test family for demonstration

### Manual Database Initialization

If you need to reinitialize the database separately:

```powershell
cd "C:\path\to\FamilyTree\backend"
.\init-db-only.ps1
```

This is useful for:
- Setting up the database before first run
- Resetting database schema
- Creating sample data without starting the server

## Troubleshooting

### Backend won't start
- Ensure Neo4j is running and accessible
- Check `backend/.env` has correct Neo4j credentials
- Verify Python is installed: `python --version`
- **Check database initialization output for connection errors**

### Database initialization fails
- Make sure Neo4j is running (check http://localhost:7474)
- Verify credentials in `backend/.env` match your Neo4j database
- Check if Neo4j is accepting connections on port 7687
- Try connecting to Neo4j Browser manually to test credentials

### Frontend won't start
- Verify Node.js is installed: `node --version`
- Try deleting `frontend/node_modules` and running `npm install`

### Can't connect to backend from frontend
- Ensure backend is running on port 5000
- Check `frontend/.env` has `VITE_API_URL=http://localhost:5000`
- Check firewall isn't blocking local connections

## Next Steps

1. **The database is automatically initialized on first backend startup!**
2. **Populate additional test data** (optional): Run `python backend/populate_dummy_data.py`
3. **Access Neo4j Browser**: http://localhost:7474
4. **Start building your family tree!**

## Stopping the Application

Press `Ctrl+C` in each PowerShell window to stop the servers.
