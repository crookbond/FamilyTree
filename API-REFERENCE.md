# Family Tree API Reference

## Base URL
```
http://localhost:5000/api
```

## Table of Contents
- [Health Check](#health-check)
- [Person Endpoints](#person-endpoints)
- [Search Endpoints](#search-endpoints)
- [Privacy Endpoints](#privacy-endpoints)
- [User Endpoints](#user-endpoints)
- [Relationship Endpoints](#relationship-endpoints)

---

## Health Check

### Check API Health
```
GET /health
```

**Response:**
```json
{
  "status": "healthy"
}
```

---

## Person Endpoints

### Get All Persons
```
GET /persons
```

**Description:** Returns all persons including private nodes. Use `/persons/search` for filtered results.

**Response:**
```json
[
  {
    "id": "person-uuid",
    "firstName": "John",
    "lastName": "Doe",
    "location": "New York, NY",
    "birthday": "1990-01-15",
    "parent1": "parent-uuid-1",
    "parent2": "parent-uuid-2",
    "spouse": ["spouse-uuid"],
    "children": ["child-uuid-1", "child-uuid-2"],
    "birthDate": "1990-01-15",
    "deathDate": null,
    "gender": "Male",
    "photoUrl": null,
    "bio": "Sample bio",
    "claimedBy": "user-uuid",
    "isPrivate": false,
    "misc": {}
  }
]
```

### Get Person by ID
```
GET /persons/{personId}
```

**Response:** Same as person object above

**Error (404):**
```json
{
  "error": "Person not found"
}
```

### Create Person
```
POST /persons
```

**Request Body:**
```json
{
  "firstName": "John",
  "lastName": "Doe",
  "birthday": "1990-01-15",
  "gender": "Male",
  "location": "New York, NY",
  "parent1": "parent-uuid-1",  // optional
  "parent2": "parent-uuid-2",  // optional
  "claimedBy": "user-uuid",     // optional
  "isPrivate": false            // optional, default: false
}
```

**Response (201):** Created person object

### Update Person
```
PUT /persons/{personId}
```

**Request Body:** Same as create (partial updates supported)

**Response (200):** Updated person object

### Delete Person
```
DELETE /persons/{personId}
```

**Response (200):**
```json
{
  "message": "Person deleted"
}
```

---

## Search Endpoints

### Search Persons (🆕 Privacy-Aware)
```
GET /persons/search?includePrivate=false
```

**Query Parameters:**
- `includePrivate` (optional): `true` to include private nodes (default: `false`)

**Description:** Returns persons filtered by privacy settings. Private nodes are excluded by default.

**Response:** Array of person objects (same format as GET /persons)

**Examples:**
```bash
# Get only public persons
GET /persons/search

# Get all persons (including private)
GET /persons/search?includePrivate=true
```

---

## Privacy Endpoints

### Toggle Privacy (🆕)
```
POST /persons/{personId}/toggle-privacy
```

**Description:** Toggle privacy setting for a person. Only the user who claimed the node can perform this action.

**Request Body:**
```json
{
  "userId": "user-uuid"
}
```

**Success Response (200):**
```json
{
  "success": true,
  "person": { /* updated person object */ },
  "message": "Privacy enabled"  // or "Privacy disabled"
}
```

**Error Responses:**

**400 - Missing userId:**
```json
{
  "error": "userId is required"
}
```

**403 - Not Authorized:**
```json
{
  "error": "Not authorized or person not found"
}
```

---

## User Endpoints

### Register User
```
POST /auth/register
```

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "secure-password",
  "firstName": "John",
  "lastName": "Doe",
  "birthday": "1990-01-15"
}
```

**Success Response (201):**
```json
{
  "id": "user-uuid",
  "email": "user@example.com",
  "firstName": "John",
  "lastName": "Doe",
  "birthday": "1990-01-15",
  "createdAt": "2025-11-16T10:30:00Z",
  "requiresClaim": false,  // or true with matchedPerson
  "person": { /* auto-created person object */ }
}
```

### Login User
```
POST /auth/login
```

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "secure-password"
}
```

**Success Response (200):**
```json
{
  "success": true,
  "user": { /* user object */ }
}
```

**Error (401):**
```json
{
  "error": "Invalid credentials"
}
```

---

## Relationship Endpoints

### Get Person's Parents
```
GET /persons/{personId}/parents
```

**Response:**
```json
{
  "parent1": "parent-uuid-1",
  "parent2": "parent-uuid-2"
}
```

### Get Person's Children
```
GET /persons/{personId}/children
```

**Response:**
```json
{
  "children": ["child-uuid-1", "child-uuid-2"]
}
```

### Get Person's Siblings
```
GET /persons/{personId}/siblings
```

**Response:**
```json
{
  "siblings": ["sibling-uuid-1", "sibling-uuid-2"]
}
```

### Get Person's Step-Siblings
```
GET /persons/{personId}/step-siblings
```

**Response:**
```json
{
  "stepSiblings": ["step-sibling-uuid"]
}
```

### Get Person's Ancestors
```
GET /persons/{personId}/ancestors?depth=1
```

**Query Parameters:**
- `depth`: Generation depth (1=grandparents, 2=great-grandparents, etc.)

**Response:**
```json
{
  "ancestors": ["grandparent-uuid-1", "grandparent-uuid-2"],
  "depth": 1
}
```

### Get Person's Uncles/Aunts
```
GET /persons/{personId}/uncles?relationship=0
```

**Query Parameters:**
- `relationship`: Filter by gender (0=all, 1=uncles only, 2=aunts only)

**Response:**
```json
{
  "uncles": ["uncle-uuid-1", "aunt-uuid-1"]
}
```

### Get Person's Step-Parents
```
GET /persons/{personId}/step-parents
```

**Response:**
```json
{
  "stepParents": ["step-parent-uuid"]
}
```

---

## Parent Claim Endpoints

### Create Parent Claim (Child → Parent)
```
POST /parent-claims
```

**Request Body:**
```json
{
  "userId": "user-uuid",
  "requesterPersonId": "child-person-uuid",
  "requestedParentId": "parent-person-uuid",
  "parentSlot": 1  // 1 or 2
}
```

**Response (201):** Created claim object

### Get Pending Claims for Person
```
GET /parent-claims/pending/{personId}
```

**Response:** Array of pending claim objects

### Accept Parent Claim
```
POST /parent-claims/{claimId}/accept
```

**Request Body:**
```json
{
  "userId": "user-uuid"
}
```

**Response (200):**
```json
{
  "success": true,
  "message": "Parent claim accepted",
  "childMerge": { /* merge result */ },
  "parentMerge": { /* merge result */ }
}
```

### Reject Parent Claim
```
POST /parent-claims/{claimId}/reject
```

**Request Body:**
```json
{
  "userId": "user-uuid"
}
```

**Response (200):**
```json
{
  "success": true,
  "message": "Parent claim rejected"
}
```

---

## Tree Management Endpoints

### Collapse Tree
```
POST /collapse-tree/{personId}
```

**Description:** Collapses the tree by finding and merging all duplicate descendants of a person. When someone claims a node, this automatically runs to merge duplicate nodes (same name and birthday) in the descendant tree. Can also be manually triggered.

**Response (200):**
```json
{
  "message": "Collapsed tree: merged 3 duplicate descendant(s)",
  "merged": 3,
  "details": [
    {
      "person": "John Doe",
      "id": "person-uuid",
      "duplicates_merged": 2
    },
    {
      "person": "Jane Smith",
      "id": "person-uuid-2",
      "duplicates_merged": 1
    }
  ]
}
```

**Note:** This endpoint is automatically called when a user claims a node. It:
1. Finds all descendants of the specified person
2. Identifies duplicates (same firstName, lastName, and birthday)
3. Merges duplicate nodes by consolidating relationships
4. Updates all references to point to the canonical node
5. Deletes duplicate nodes

---

## Error Responses

All endpoints may return the following error responses:

### 400 Bad Request
```json
{
  "error": "Missing required field: firstName"
}
```

### 404 Not Found
```json
{
  "error": "Person not found"
}
```

### 403 Forbidden
```json
{
  "error": "Not authorized or person not found"
}
```

### 500 Internal Server Error
```json
{
  "error": "Database connection error"
}
```

---

## Privacy Feature Summary

### 🔒 Privacy-Aware Endpoints

The following endpoints respect privacy settings:

- ✅ `GET /persons/search` - Excludes private nodes by default
- ✅ `POST /persons/{id}/toggle-privacy` - Toggle privacy (owner only)

### 📋 Privacy Field

All person objects include the `isPrivate` field:
- `true`: Node hidden from search results
- `false`: Node visible in search results (default)

### 🔐 Authorization

Privacy toggle requires:
1. Valid `userId` in request body
2. User must own the node (`claimedBy` field matches `userId`)

For more details, see [PRIVACY-FEATURE.md](PRIVACY-FEATURE.md)
