# Family Tree Application

A web-based family tree application built with React, TypeScript, Python Flask, and Neo4j graph database.

## Project Structure

```
FamilyTree/
├── frontend/              # React + TypeScript frontend
│   ├── src/
│   │   ├── components/   # React components
│   │   ├── pages/        # Page components
│   │   ├── services/     # API services
│   │   ├── types/        # TypeScript type definitions
│   │   ├── utils/        # Utility functions
│   │   ├── App.tsx       # Main app component
│   │   └── main.tsx      # Entry point
│   ├── package.json
│   └── vite.config.ts
│
├── backend/              # Python Flask backend
│   ├── api/             # API routes
│   ├── models/          # Data models
│   ├── services/        # Business logic
│   ├── config/          # Configuration
│   ├── app.py           # Flask application
│   └── requirements.txt
│
└── README.md
```

## Tech Stack

### Frontend
- React 18
- TypeScript
- Vite (build tool)
- React Flow Renderer (for graph visualization)
- Axios (API calls)

### Backend
- Python 3.x
- Flask (web framework)
- Neo4j (graph database)
- Flask-CORS (CORS support)

## Prerequisites

- Node.js (v18+)
- Python (v3.9+)
- Neo4j Database (v5+)

## Setup Instructions

### 1. Neo4j Database Setup

**Option A: Neo4j Desktop (Recommended for development)**
1. Download and install [Neo4j Desktop](https://neo4j.com/download/)
2. Create a new project and database
3. Start the database
4. Note the bolt URL (usually `bolt://localhost:7687`), username, and password

**Option B: Neo4j Docker**
```bash
docker run \
  --name neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/your-password \
  neo4j:latest
```

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Edit .env with your Neo4j credentials

# Run the backend
python app.py
```

The backend will start on `http://localhost:5000`

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

The frontend will start on `http://localhost:3000`

## AI model (the "Ask or tell" box)

The assistant works with any AI provider; without one it falls back to a rule-based parser
(English, Hindi, Hinglish). Pick one in `backend/.env` (details in `backend/services/llm.py`):

| Provider | Settings |
|---|---|
| Anthropic (default) | `ANTHROPIC_API_KEY=...` (or `ant auth login`), optional `LLM_MODEL=claude-opus-5-5` |
| OpenRouter | `LLM_PROVIDER=openrouter`, `LLM_API_KEY=...`, `LLM_MODEL=anthropic/claude-opus-5-5` (or any model it lists) |
| OpenAI | `LLM_PROVIDER=openai`, `LLM_API_KEY=...`, `LLM_MODEL=gpt-5` |
| Google Gemini | `LLM_PROVIDER=gemini`, `LLM_API_KEY=...`, `LLM_MODEL=gemini-2.5-pro` |
| Mistral, Groq, DeepSeek | `LLM_PROVIDER=mistral` / `groq` / `deepseek`, `LLM_API_KEY=...`, `LLM_MODEL=...` |
| Ollama (local) | `LLM_PROVIDER=ollama`, `LLM_MODEL=llama3.1` (no key) |
| Anything OpenAI-compatible | `LLM_PROVIDER=compatible`, `LLM_BASE_URL=https://.../v1`, `LLM_API_KEY=...`, `LLM_MODEL=...` |

`GET /api/assistant/status` shows which provider and model are in use. Choose a model that is good
at following a JSON schema; small local models may misread family sentences.

## API Endpoints

### Persons
- `GET /api/persons` - Get all persons
- `GET /api/persons/:id` - Get person by ID
- `POST /api/persons` - Create new person
- `PUT /api/persons/:id` - Update person
- `DELETE /api/persons/:id` - Delete person

### Relationships
- `POST /api/relationships` - Create relationship
- `GET /api/relationships/person/:id` - Get relationships for person
- `DELETE /api/relationships/:id` - Delete relationship

### Health Check
- `GET /api/health` - API health check

## Data Models

### Person
```typescript
{
  id: string
  firstName: string
  lastName: string
  birthDate?: string
  deathDate?: string
  gender?: 'male' | 'female' | 'other'
  photoUrl?: string
  bio?: string
}
```

### Relationship
```typescript
{
  id: string
  type: 'parent' | 'child' | 'spouse' | 'sibling'
  fromPersonId: string
  toPersonId: string
  startDate?: string
  endDate?: string
}
```

## Development

### Frontend Development
```bash
cd frontend
npm run dev      # Start dev server
npm run build    # Build for production
npm run lint     # Run linter
```

### Backend Development
```bash
cd backend
python app.py    # Run Flask server
```

## Next Steps

1. Set up Neo4j database and configure credentials
2. Run backend server
3. Run frontend development server
4. Start building UI components for:
   - Adding/editing persons
   - Creating relationships
   - Visualizing the family tree
   - Search and filter functionality

## Future Enhancements

- [ ] User authentication
- [ ] Photo upload functionality
- [ ] Export family tree (PDF, image)
- [ ] Import from GEDCOM format
- [ ] Advanced search and filtering
- [ ] Timeline view
- [ ] Statistics and insights
- [ ] Mobile responsive design
- [ ] Multiple family trees per user

## License

Copyright © 2026 Rohit Dube. Family Tree is free software under the **GNU Affero
General Public License, version 3 only** (`AGPL-3.0-only`); see [`LICENSE`](./LICENSE).
You may use, study, change and share it, but if you distribute it **or run a modified
version as a network service**, you must release your complete source under the same
license.
