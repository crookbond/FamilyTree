# Privacy Feature Documentation

## Overview

The Family Tree application now includes a **Privacy Toggle** feature that allows users to control the visibility of their person nodes in search results. When privacy is enabled, the person's node becomes invisible to search queries, protecting their information from being discovered by other users.

## Features

### Privacy Control
- ✅ **User-controlled**: Only the user who claimed a person node can toggle its privacy
- ✅ **Search filtering**: Private nodes are excluded from search results by default
- ✅ **Database indexed**: Privacy queries are optimized with database indexing
- ✅ **Logged changes**: All privacy changes are logged for audit purposes

### Security
- Authorization required: Users can only toggle privacy for nodes they own (`claimedBy` field)
- Non-owners receive a 403 Forbidden error if they attempt to change privacy settings
- Privacy setting persists in the database

## API Endpoints

### 1. Search Persons (with Privacy Filtering)

**Endpoint:** `GET /api/persons/search`

**Query Parameters:**
- `includePrivate` (optional): Set to `true` to include private nodes (default: `false`)

**Description:** Returns a list of persons, excluding private nodes by default.

**Example Requests:**

```bash
# Search without private nodes (default)
curl http://localhost:5000/api/persons/search

# Search including private nodes
curl http://localhost:5000/api/persons/search?includePrivate=true
```

**Response:**
```json
[
  {
    "id": "person-uuid",
    "firstName": "John",
    "lastName": "Doe",
    "birthday": "1990-01-15",
    "isPrivate": false,
    ...
  }
]
```

### 2. Toggle Privacy

**Endpoint:** `POST /api/persons/{personId}/toggle-privacy`

**Request Body:**
```json
{
  "userId": "user-uuid"
}
```

**Description:** Toggles the privacy setting for a person node. Only the user who claimed the node can perform this action.

**Example Request:**

```bash
curl -X POST http://localhost:5000/api/persons/abc-123/toggle-privacy \
  -H "Content-Type: application/json" \
  -d '{"userId": "user-xyz-789"}'
```

**Success Response (200):**
```json
{
  "success": true,
  "person": {
    "id": "abc-123",
    "firstName": "Jane",
    "lastName": "Smith",
    "isPrivate": true,
    ...
  },
  "message": "Privacy enabled"
}
```

**Error Response - Not Authorized (403):**
```json
{
  "error": "Not authorized or person not found"
}
```

**Error Response - Missing userId (400):**
```json
{
  "error": "userId is required"
}
```

### 3. Get All Persons (Backward Compatibility)

**Endpoint:** `GET /api/persons`

**Description:** Returns ALL persons including private ones. This endpoint is maintained for backward compatibility and internal use.

**Note:** For search functionality, use `/api/persons/search` instead.

## Database Schema Updates

### Person Node Properties

The `Person` node now includes:
```cypher
{
  id: String (unique),
  firstName: String,
  lastName: String,
  ...
  isPrivate: Boolean (default: false),  // NEW FIELD
  claimedBy: String,  // User ID who owns this node
  ...
}
```

### Indexes

A new index has been added for query performance:
```cypher
CREATE INDEX person_isPrivate IF NOT EXISTS
FOR (p:Person) ON (p.isPrivate)
```

## Usage Examples

### Frontend Integration

#### Toggle Privacy for User's Profile

```javascript
async function togglePrivacy(personId, userId) {
  try {
    const response = await fetch(
      `http://localhost:5000/api/persons/${personId}/toggle-privacy`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ userId }),
      }
    );

    if (!response.ok) {
      throw new Error('Failed to toggle privacy');
    }

    const data = await response.json();
    console.log(data.message); // "Privacy enabled" or "Privacy disabled"
    return data.person;
  } catch (error) {
    console.error('Error toggling privacy:', error);
  }
}
```

#### Search for Public Persons Only

```javascript
async function searchPublicPersons() {
  try {
    const response = await fetch(
      'http://localhost:5000/api/persons/search'
    );
    const persons = await response.json();
    return persons; // Only returns public profiles
  } catch (error) {
    console.error('Error searching persons:', error);
  }
}
```

#### Display Privacy Toggle in Profile

```jsx
function PersonProfile({ person, currentUserId }) {
  const [isPrivate, setIsPrivate] = useState(person.isPrivate);
  const canEdit = person.claimedBy === currentUserId;

  const handleTogglePrivacy = async () => {
    const updated = await togglePrivacy(person.id, currentUserId);
    if (updated) {
      setIsPrivate(updated.isPrivate);
    }
  };

  return (
    <div>
      <h2>{person.firstName} {person.lastName}</h2>

      {canEdit && (
        <label>
          <input
            type="checkbox"
            checked={isPrivate}
            onChange={handleTogglePrivacy}
          />
          Make profile private (hidden from search)
        </label>
      )}

      {isPrivate && canEdit && (
        <p className="privacy-notice">
          🔒 Your profile is private and won't appear in searches
        </p>
      )}
    </div>
  );
}
```

## Logging

All privacy changes are logged with detailed information:

```
2025-11-16 14:30:45 - __main__ - INFO - === Incoming Request ===
2025-11-16 14:30:45 - __main__ - INFO - Method: POST
2025-11-16 14:30:45 - __main__ - INFO - Path: /api/persons/abc-123/toggle-privacy
2025-11-16 14:30:45 - __main__ - INFO - Body: {'userId': 'user-xyz-789'}
2025-11-16 14:30:45 - __main__ - INFO - === Outgoing Response ===
2025-11-16 14:30:45 - __main__ - INFO - Status: 200 OK
2025-11-16 14:30:45 - __main__ - INFO - Duration: 0.042s
2025-11-16 14:30:45 - __main__ - INFO - PRIVACY CHANGE: Person abc-123 (Jane Smith) - Privacy: ENABLED
2025-11-16 14:30:45 - __main__ - INFO - ========================
```

## Migration Guide

### Existing Databases

When you run the database initialization script (`init_db.py`), it will automatically:

1. Create the `isPrivate` index if it doesn't exist
2. Set default value of `false` for all existing person nodes

No manual migration is required!

### Code Updates

If you have existing code using `/api/persons`:

**Before:**
```javascript
// This returns ALL persons (including private)
const persons = await fetch('/api/persons').then(r => r.json());
```

**After:**
```javascript
// Use search endpoint for filtered results
const persons = await fetch('/api/persons/search').then(r => r.json());
```

## Privacy Considerations

### What Gets Hidden
- Person appears in search results (`/api/persons/search`)
- Person node details when accessed by non-owners

### What Doesn't Get Hidden
- Direct queries by ID still work (`/api/persons/{id}`)
- Family relationships (parents, children, siblings)
- Admin/internal queries using `includePrivate=true`

### Recommended Usage
For maximum privacy, combine with authentication and authorization:
- Implement user authentication
- Restrict direct ID access to authenticated users
- Use privacy setting as an additional layer of protection

## Testing

### Test Privacy Toggle

```bash
# Create a person
curl -X POST http://localhost:5000/api/persons \
  -H "Content-Type: application/json" \
  -d '{
    "firstName": "Test",
    "lastName": "User",
    "birthday": "1990-01-01",
    "claimedBy": "test-user-123"
  }'

# Get the person ID from response, then toggle privacy
curl -X POST http://localhost:5000/api/persons/{PERSON_ID}/toggle-privacy \
  -H "Content-Type: application/json" \
  -d '{"userId": "test-user-123"}'

# Verify person is hidden from search
curl http://localhost:5000/api/persons/search
# Person should not appear in results

# Verify person still accessible by ID
curl http://localhost:5000/api/persons/{PERSON_ID}
# Person details still returned
```

## Future Enhancements

Potential improvements:
- [ ] Granular privacy levels (public, friends, private)
- [ ] Privacy for specific fields (hide birth date but show name)
- [ ] Privacy inheritance (apply to all descendants)
- [ ] Temporary privacy (scheduled public/private transitions)
- [ ] Privacy groups (share with specific users)

## Support

For issues or questions about the privacy feature:
1. Check the backend logs for error details
2. Verify the user owns the node (check `claimedBy` field)
3. Ensure database indexes are created (run `init_db.py`)
4. Review API endpoint documentation above
