# Family Tree Application - Deployment Guide

## 📋 Table of Contents
1. [Prerequisites](#prerequisites)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Starting the Application](#starting-the-application)
5. [Testing](#testing)
6. [Project Structure](#project-structure)
7. [Deployment to Production](#deployment-to-production)

---

## Prerequisites

### Required Software
- **Neo4j Database** (4.0+)
  - Download: https://neo4j.com/download/
  - Or use Neo4j Desktop
- **Python** 3.8+
- **Node.js** 16+ and npm
- **Windows**: PowerShell or WSL2

### System Requirements
- 4GB RAM minimum (8GB recommended)
- 2GB free disk space
- Network access to localhost ports 5000, 3000, 7474, 7687

---

## Installation

### 1. Clone/Download the Project
```bash
cd /path/to/FamilyTree
```

### 2. Backend Setup

#### Install Python Dependencies
```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

pip install -r requirements.txt
```

#### Configure Environment
1. Copy `.env.example` to `.env`
2. Update database credentials:
```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here
NEO4J_DATABASE=familytree
SECRET_KEY=your-secret-key-change-in-production
```

#### Initialize Database
```powershell
python init_db.py
```

### 3. Frontend Setup
```powershell
cd frontend
npm install
```

---

## Configuration

### Backend Configuration (`backend/.env`)
```env
# Flask Configuration
SECRET_KEY=your-secret-key-change-in-production
FLASK_DEBUG=True  # Set to False in production

# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=familytree
```

### Frontend Configuration
The frontend connects to `http://localhost:5000/api` by default.

For production, update the API URL in the frontend configuration.

---

## Starting the Application

### Development Mode

#### Start Backend (Windows)
```powershell
.\start-backend.ps1
```

#### Start Backend (Linux/WSL)
```bash
./start-backend.sh
```

#### Start Frontend
```bash
./start-frontend.sh
```

**Access the application:**
- Frontend: http://localhost:3000
- Backend API: http://localhost:5000/api
- Neo4j Browser: http://localhost:7474

### Production Mode

See [Deployment to Production](#deployment-to-production) section below.

---

## Testing

### Backend API Tests
```powershell
cd backend
.\venv\Scripts\python tests\run_all_tests.py
```

### Frontend Tests (from root)
```powershell
.\test-api.ps1
```

### Test Database Population
```powershell
cd backend
.\venv\Scripts\python tests\seed_data\fast_seed_1000.py
```
This creates 1000+ test persons with emails, phones, and family relationships.

---

## Project Structure

```
FamilyTree/
├── backend/
│   ├── api/                    # API routes
│   │   ├── routes.py          # Main route definitions
│   │   └── auth_middleware.py # Authentication
│   ├── config/                 # Configuration
│   ├── models/                 # Data models
│   ├── services/               # Business logic
│   │   └── neo4j_service.py   # Database service
│   ├── tests/                  # Test suite
│   │   ├── test_*.py          # Unit tests
│   │   ├── run_all_tests.py   # Test runner
│   │   ├── seed_data/         # Database seeding scripts
│   │   └── utilities/         # Test utilities
│   ├── tools/                  # Utility tools
│   │   ├── visualize_tree.py  # Tree visualization
│   │   └── verify_data.py     # Data verification
│   ├── app.py                  # Flask application
│   ├── init_db.py              # Database initialization
│   └── requirements.txt        # Python dependencies
│
├── frontend/                   # React/Vue frontend application
│   ├── src/                    # Source code
│   ├── public/                 # Static assets
│   ├── package.json           # Node dependencies
│   └── ...
│
├── .venv/                      # Optional root virtual environment
├── start-backend.ps1          # Windows backend starter
├── start-backend.sh           # Linux/Mac backend starter
├── start-frontend.sh          # Frontend starter
├── test-api.ps1               # API test suite
├── README.md                  # Project overview
├── API-REFERENCE.md           # API documentation
├── DATABASE-INFO.md           # Database schema info
└── DEPLOYMENT.md              # This file
```

---

## Deployment to Production

### 1. Backend Deployment

#### Option A: VPS/Cloud Server (Recommended)

**Prerequisites:**
- Ubuntu 20.04+ or similar Linux server
- Domain name (optional but recommended)
- SSL certificate (Let's Encrypt recommended)

**Steps:**

1. **Install Dependencies**
```bash
sudo apt update
sudo apt install python3 python3-pip python3-venv nginx
```

2. **Deploy Application**
```bash
cd /var/www
git clone your-repo familytree
cd familytree/backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install gunicorn  # Production WSGI server
```

3. **Configure Environment**
```bash
cp .env.example .env
# Edit .env with production credentials
nano .env
```

4. **Create Systemd Service**
Create `/etc/systemd/system/familytree.service`:
```ini
[Unit]
Description=Family Tree Backend
After=network.target

[Service]
User=www-data
WorkingDirectory=/var/www/familytree/backend
Environment="PATH=/var/www/familytree/backend/venv/bin"
ExecStart=/var/www/familytree/backend/venv/bin/gunicorn -w 4 -b 127.0.0.1:5000 app:app

[Install]
WantedBy=multi-user.target
```

5. **Configure Nginx**
Create `/etc/nginx/sites-available/familytree`:
```nginx
server {
    listen 80;
    server_name yourdomain.com;

    location /api/ {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location / {
        root /var/www/familytree/frontend/build;
        try_files $uri /index.html;
    }
}
```

6. **Start Services**
```bash
sudo systemctl enable familytree
sudo systemctl start familytree
sudo systemctl enable nginx
sudo systemctl restart nginx
```

#### Option B: Docker Deployment (Alternative)

**Create `Dockerfile` in backend/**:
```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "app:app"]
```

**Build and Run**:
```bash
docker build -t familytree-backend .
docker run -d -p 5000:5000 --env-file .env familytree-backend
```

### 2. Frontend Deployment

**Build for Production**:
```bash
cd frontend
npm run build
```

The `build/` directory contains the static files to deploy.

**Deploy to:**
- **Nginx/Apache**: Serve the `build/` directory
- **Vercel/Netlify**: Connect your Git repository
- **AWS S3 + CloudFront**: Upload build files

### 3. Neo4j Database

**Production Options:**
1. **Neo4j Aura** (Cloud managed): https://neo4j.com/cloud/aura/
2. **Self-hosted Neo4j Enterprise**
3. **Neo4j on Cloud VPS**

**Backup Strategy:**
```bash
# Backup
neo4j-admin dump --database=familytree --to=/backups/familytree-$(date +%Y%m%d).dump

# Restore
neo4j-admin load --from=/backups/familytree-20231201.dump --database=familytree
```

### 4. Security Checklist

- [ ] Change `SECRET_KEY` in `.env`
- [ ] Set `FLASK_DEBUG=False`
- [ ] Use strong Neo4j password
- [ ] Enable HTTPS/SSL
- [ ] Configure CORS properly
- [ ] Set up firewall rules
- [ ] Enable Neo4j authentication
- [ ] Regular database backups
- [ ] Monitor application logs
- [ ] Keep dependencies updated

### 5. Environment Variables for Production

```env
# Production .env
SECRET_KEY=very-long-random-secret-key-here
FLASK_DEBUG=False
FLASK_ENV=production

NEO4J_URI=bolt://your-neo4j-server:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=strong-password-here
NEO4J_DATABASE=familytree

# Optional
CORS_ORIGINS=https://yourdomain.com
LOG_LEVEL=INFO
```

---

## Monitoring & Maintenance

### Logs
```bash
# Backend logs (systemd)
sudo journalctl -u familytree -f

# Neo4j logs
tail -f /var/lib/neo4j/logs/neo4j.log

# Nginx logs
tail -f /var/log/nginx/access.log
```

### Health Checks
- Backend: `curl http://localhost:5000/api/health`
- Neo4j: Check port 7687 connectivity
- Frontend: Check HTTP status

### Database Maintenance
```cypher
// Check database size
CALL dbms.queryJmx("org.neo4j:instance=kernel#0,name=Store file sizes")
YIELD attributes RETURN attributes.TotalStoreSize.value;

// Check relationship count
MATCH ()-[r]->() RETURN count(r);
```

---

## Troubleshooting

### Backend won't start
- Check Neo4j is running: `neo4j status`
- Verify .env credentials
- Check Python version: `python --version`
- Review logs: `journalctl -u familytree`

### Frontend can't connect to backend
- Check CORS configuration
- Verify API URL in frontend
- Check firewall rules
- Test API: `curl http://localhost:5000/api/health`

### Database connection errors
- Verify Neo4j is running
- Check Neo4j bolt port (7687)
- Confirm database name exists
- Test credentials in Neo4j Browser

---

## Support

For issues or questions:
1. Check logs first
2. Review API documentation: `API-REFERENCE.md`
3. Verify database schema: `DATABASE-INFO.md`
4. Run test suite to verify functionality

---

## License

[Your License Here]

---

**Last Updated**: December 2025
**Version**: 1.0.0
