# Family Tree Database Information

## Database Name: `familytree`

The Family Tree application uses a dedicated Neo4j database called **`familytree`**.

## Automatic Database Management

The application automatically manages the database during initialization:

### On First Run:
1. ✅ Checks if `familytree` database exists
2. ✅ Creates it if not found
3. ✅ Verifies database is online
4. ✅ Creates constraints and indexes
5. ✅ Ready to use!

### On Subsequent Runs:
1. ✅ Detects existing `familytree` database
2. ✅ Verifies it's online
3. ✅ Uses existing data
4. ✅ Updates schema if needed (constraints/indexes)

## Configuration

Database settings are configured in `backend/.env`:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password
NEO4J_DATABASE=familytree
```

## How It Works

### During Initialization (`init_db.py`):

```python
# The script automatically:
1. Connects to Neo4j system database
2. Runs: SHOW DATABASES
3. Checks if 'familytree' exists
4. If not: CREATE DATABASE familytree
5. Switches to familytree database
6. Creates schema (constraints, indexes)
```

### During Application Runtime (`neo4j_service.py`):

```python
# All database operations use:
self.driver.session(database="familytree")
```

## Database Schema

### Node Labels:
- `Person` - Family tree members
- `User` - Application users
- `ParentClaim` - Parent-child relationship claims

### Constraints:
- `Person.id` - Unique
- `User.id` - Unique
- `User.email` - Unique
- `ParentClaim.id` - Unique

### Indexes:
- `Person.firstName`
- `Person.lastName`
- `Person.birthday`
- `Person.claimedBy`
- `Person.isPrivate` (for privacy filtering)
- `User.email`
- `ParentClaim.status`
- `ParentClaim.targetId`

## Accessing the Database

### Via Neo4j Browser:
1. Open: http://localhost:7474
2. Login with credentials
3. **Select database:** Use dropdown to switch to `familytree`

   ```cypher
   :use familytree
   ```

4. Query your data:
   ```cypher
   // See all persons
   MATCH (p:Person) RETURN p LIMIT 25

   // See database stats
   CALL db.stats.retrieve('GRAPH COUNTS')
   ```

### Via Cypher Shell:
```bash
cypher-shell -u neo4j -p password -d familytree
```

### Via Python (Application Code):
```python
from services.neo4j_service import Neo4jService

service = Neo4jService()
# Automatically connects to 'familytree' database
persons = service.get_all_persons()
```

## Database Operations

### View All Databases:
```cypher
:use system
SHOW DATABASES
```

**Expected Output:**
```
name        | status
------------|--------
familytree  | online
neo4j       | online
system      | online
```

### Check Database Status:
```cypher
SHOW DATABASE familytree YIELD name, currentStatus
```

### Database Size:
```cypher
:use familytree
CALL db.stats.retrieve('GRAPH COUNTS')
```

## Backup & Restore

### Export Data (Cypher Shell):
```bash
# Export all data
cypher-shell -u neo4j -p password -d familytree \
  "MATCH (n) RETURN n" > familytree_backup.cypher
```

### Dump Database (neo4j-admin):
```bash
# Stop Neo4j first
neo4j stop

# Create dump
neo4j-admin database dump familytree --to-path=/path/to/backups

# Restore from dump
neo4j-admin database load familytree --from-path=/path/to/backups

# Start Neo4j
neo4j start
```

## Troubleshooting

### Database Not Found
If you see: `Database does not exist: familytree`

**Solution:**
```bash
# Run initialization script
cd backend
python init_db.py
```

### Database Offline
If database status is not "online":

```cypher
:use system
START DATABASE familytree
```

### Switch Database in Browser
```cypher
:use familytree
```

### Check Current Database
```cypher
CALL db.info()
```

## Migration from Default Database

If you previously used the default `neo4j` database:

### Option 1: Keep Using Default Database
Edit `backend/.env`:
```env
NEO4J_DATABASE=neo4j
```

### Option 2: Migrate Data to familytree
```cypher
// In neo4j browser
:use neo4j

// Export all persons
MATCH (p:Person)
WITH collect(p) as persons
CALL apoc.export.json.data(persons, [], null,
  {stream: true, jsonFormat: "JSON"})
YIELD file, source, format, nodes, relationships

// Then import to familytree database
:use familytree
// Use APOC or manual recreation
```

## Neo4j Version Compatibility

- ✅ **Neo4j 4.x+**: Full support (multi-database)
- ⚠️ **Neo4j 3.x**: Falls back to default database
- ℹ️ The code includes fallback logic for older versions

### Version Check:
```cypher
CALL dbms.components()
YIELD name, versions
RETURN name, versions
```

## Performance Tips

### Use Indexes:
All searches benefit from indexes created during initialization.

### Connection Pooling:
The driver automatically manages connection pooling.

### Query Optimization:
```cypher
// Good: Uses index
MATCH (p:Person {id: $personId}) RETURN p

// Good: Uses privacy index
MATCH (p:Person WHERE p.isPrivate <> true) RETURN p

// Avoid: Full table scan
MATCH (p:Person WHERE p.bio CONTAINS 'text') RETURN p
```

## Security

### Change Default Password:
```cypher
:use system
ALTER CURRENT USER SET PASSWORD FROM 'password' TO 'NewSecurePassword123!'
```

Then update `backend/.env`:
```env
NEO4J_PASSWORD=NewSecurePassword123!
```

### Database-Level Access Control:
```cypher
// Create read-only user for familytree
CREATE USER readonly SET PASSWORD 'ReadOnlyPass123!'
GRANT ACCESS ON DATABASE familytree TO readonly
GRANT MATCH {*} ON GRAPH familytree TO readonly
```

## Summary

- 🗄️ **Database Name:** `familytree`
- 🔄 **Auto-created:** Yes (on first run)
- 📍 **Location:** Neo4j server
- 🔗 **Connection:** `bolt://localhost:7687`
- 🔒 **Isolated:** Separate from other databases
- 📊 **Schema:** Constraints + Indexes auto-created
- ✅ **Ready:** No manual setup required!

Just run `start-backend.ps1` and everything is handled automatically!
