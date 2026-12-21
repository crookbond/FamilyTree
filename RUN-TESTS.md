# How to Test the Family Tree Application

## Prerequisites

Before testing, you need Neo4j running. The application will automatically create the `familytree` database.

## Step-by-Step Testing Guide

### Step 1: Start Neo4j

**Using Neo4j Desktop:**
1. Open Neo4j Desktop
2. Start your database
3. Verify it's running at http://localhost:7474

**Or using Docker:**
```powershell
docker run --name neo4j -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:latest
```

### Step 2: Start the Backend

Open PowerShell (Windows):

```powershell
cd C:\path\to\FamilyTree
.\start-backend.ps1
```

**Expected Output:**
```
=== Starting Family Tree Backend ===
Activating virtual environment...

=== Initializing Database ===
============================================================
FAMILY TREE DATABASE INITIALIZATION
============================================================
Connecting to Neo4j at: bolt://localhost:7687
Using credentials: neo4j/********
✓ Successfully connected to Neo4j

============================================================
CHECKING DATABASE
============================================================
  Database 'familytree' not found
  Creating database 'familytree'...
  ✓ Database 'familytree' created successfully
  ✓ Successfully connected to 'familytree' database
✓ Database 'familytree' is ready

============================================================
CHECKING/CREATING CONSTRAINTS
============================================================
  ✓ Created constraint: Person.id (unique)
  ✓ Created constraint: User.id (unique)
  ✓ Created constraint: User.email (unique)
  ✓ Created constraint: ParentClaim.id (unique)

============================================================
CHECKING/CREATING INDEXES
============================================================
  ✓ Created index: Person.firstName
  ✓ Created index: Person.lastName
  ✓ Created index: Person.birthday
  ✓ Created index: Person.claimedBy
  ✓ Created index: Person.isPrivate
  ✓ Created index: User.email
  ✓ Created index: ParentClaim.status
  ✓ Created index: ParentClaim.targetId

============================================================
DATABASE STATISTICS
============================================================
  Person nodes: 0
  User nodes: 0
  ParentClaim nodes: 0
  Relationships: 0

============================================================
SAMPLE DATA
============================================================
Database is empty
This will create a sample family with:
  - 2 grandparents
  - 2 parents
  - 3 children

Create sample data? (y/n):
```

**Choose y or n for sample data, then you'll see:**
```
=== Backend Server Starting ===
API will be available at: http://localhost:5000
Logging is ENABLED - All requests and responses will be logged

Press Ctrl+C to stop the server

2025-11-16 18:30:45 - __main__ - INFO - Starting Family Tree Backend Server...
2025-11-16 18:30:45 - __main__ - INFO - Flask application initialized successfully
 * Serving Flask app 'app'
 * Debug mode: on
 * Running on http://0.0.0.0:5000
```

### Step 3: Run Automated Tests

**In a NEW PowerShell window:**

```powershell
cd C:\path\to\FamilyTree
.\test-api.ps1
```

**This will automatically test:**
1. ✅ API health check
2. ✅ Get all persons
3. ✅ Privacy-aware search
4. ✅ Create person
5. ✅ Get person by ID
6. ✅ Person appears in search
7. ✅ Register user
8. ✅ Claim person for user
9. ✅ Toggle privacy ON
10. ✅ Verify person hidden from search
11. ✅ Verify person visible with includePrivate flag
12. ✅ Toggle privacy OFF
13. ✅ Cleanup

### Step 4: Manual Browser Testing

#### Test 1: Health Check
Open browser: http://localhost:5000/api/health

**Expected:**
```json
{"status": "healthy"}
```

#### Test 2: Get All Persons
http://localhost:5000/api/persons

**Expected:** Array of persons (or empty array `[]`)

#### Test 3: Search Public Persons
http://localhost:5000/api/persons/search

**Expected:** Array of non-private persons

#### Test 4: Search Including Private
http://localhost:5000/api/persons/search?includePrivate=true

**Expected:** All persons including private ones

### Step 5: Test with cURL

**Create a Person:**
```powershell
curl -X POST http://localhost:5000/api/persons `
  -H "Content-Type: application/json" `
  -d '{\"firstName\":\"John\",\"lastName\":\"Doe\",\"birthday\":\"1990-01-15\",\"gender\":\"Male\"}'
```

**Register a User:**
```powershell
curl -X POST http://localhost:5000/api/auth/register `
  -H "Content-Type: application/json" `
  -d '{\"email\":\"test@test.com\",\"password\":\"pass123\",\"firstName\":\"Test\",\"lastName\":\"User\",\"birthday\":\"1990-01-01\"}'
```

**Toggle Privacy:**
```powershell
curl -X POST http://localhost:5000/api/persons/{PERSON_ID}/toggle-privacy `
  -H "Content-Type: application/json" `
  -d '{\"userId\":\"{USER_ID}\"}'
```

### Step 6: View Database in Neo4j Browser

1. Open http://localhost:7474
2. Login with `neo4j/password`
3. Switch to familytree database:
   ```cypher
   :use familytree
   ```

4. View all persons:
   ```cypher
   MATCH (p:Person) RETURN p LIMIT 25
   ```

5. Check privacy statistics:
   ```cypher
   MATCH (p:Person)
   RETURN p.isPrivate as private, count(p) as count
   ```

6. View the graph:
   ```cypher
   MATCH (p:Person)-[r]->(other)
   RETURN p, r, other
   LIMIT 50
   ```

### Step 7: Check Backend Logs

In the backend PowerShell window, you'll see detailed logs:

```
2025-11-16 18:35:12 - __main__ - INFO - === Incoming Request ===
2025-11-16 18:35:12 - __main__ - INFO - Method: POST
2025-11-16 18:35:12 - __main__ - INFO - Path: /api/persons/abc-123/toggle-privacy
2025-11-16 18:35:12 - __main__ - INFO - Headers: {...}
2025-11-16 18:35:12 - __main__ - INFO - Body: {'userId': 'user-xyz'}
2025-11-16 18:35:12 - __main__ - INFO - === Outgoing Response ===
2025-11-16 18:35:12 - __main__ - INFO - Status: 200 OK
2025-11-16 18:35:12 - __main__ - INFO - Duration: 0.042s
2025-11-16 18:35:12 - __main__ - INFO - PRIVACY CHANGE: Person abc-123 (John Doe) - Privacy: ENABLED
2025-11-16 18:35:12 - __main__ - INFO - ========================
```

## Troubleshooting

### Backend won't start
**Error:** `Could not connect to Neo4j`
**Solution:** Make sure Neo4j is running (check http://localhost:7474)

### Database creation fails
**Error:** `Failed to setup database 'familytree'`
**Solution:** Verify you're using Neo4j 4.0+ or it will fall back to default database

### Tests fail
**Error:** Connection refused
**Solution:** Make sure backend is running on port 5000

### Privacy not working
**Check:**
1. Person has `claimedBy` field set
2. User ID matches the `claimedBy` value
3. Check backend logs for authorization errors

## Quick Verification Checklist

After starting the backend:

- [ ] Health check returns `{"status":"healthy"}`
- [ ] Database initialization shows success messages
- [ ] Constraints created (4 total)
- [ ] Indexes created (8 total including `Person.isPrivate`)
- [ ] Can create persons via API
- [ ] Can search persons
- [ ] Can toggle privacy (with proper authorization)
- [ ] Private persons hidden from default search
- [ ] Backend logs show all requests
- [ ] Privacy changes are logged

## Expected Results Summary

### Database Check
```cypher
:use familytree
SHOW DATABASES
```
Should show `familytree` with status `online`

### Schema Check
```cypher
SHOW CONSTRAINTS
SHOW INDEXES
```
Should show 4 constraints and 8 indexes

### Privacy Test Flow
1. Create person → `isPrivate: false`
2. Search → Person appears
3. Toggle privacy → `isPrivate: true`
4. Search → Person does NOT appear
5. Search with `includePrivate=true` → Person appears
6. Toggle privacy → `isPrivate: false`
7. Search → Person appears again

## Success Criteria

✅ Backend starts without errors
✅ Database `familytree` created automatically
✅ All constraints and indexes created
✅ API endpoints respond correctly
✅ Privacy toggle works (owner only)
✅ Search respects privacy settings
✅ Logging shows all operations
✅ Neo4j Browser shows data in `familytree` database

## Next Steps

Once testing is complete:
1. Start the frontend: `.\start-frontend.ps1`
2. Open browser: http://localhost:3000
3. Build your family tree!

For detailed API documentation, see `API-REFERENCE.md`
For privacy feature details, see `PRIVACY-FEATURE.md`
For database information, see `DATABASE-INFO.md`
