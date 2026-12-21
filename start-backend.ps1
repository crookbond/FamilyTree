# Family Tree Backend Startup Script
# Run this from PowerShell in the project root directory

Write-Host "=== Starting Family Tree Backend ===" -ForegroundColor Green
Write-Host ""

# Navigate to backend directory
Set-Location -Path "backend"

# Check if virtual environment exists
if (Test-Path "venv\Scripts\activate.ps1")
{
    Write-Host "Activating virtual environment..." -ForegroundColor Yellow
    & .\venv\Scripts\activate.ps1
}
else
{
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    python -m venv venv
    & .\venv\Scripts\activate.ps1

    Write-Host "Installing dependencies..." -ForegroundColor Yellow
    pip install -r requirements.txt
}

Write-Host ""
Write-Host "=== Initializing Database ===" -ForegroundColor Green
Write-Host ""

# Run database initialization
python init_db.py

if ($LASTEXITCODE -ne 0)
{
    Write-Host ""
    Write-Host "Database initialization failed!" -ForegroundColor Red
    Write-Host "Please make sure Neo4j is running and check your connection settings in backend/.env" -ForegroundColor Yellow
    Write-Host ""
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host ""
Write-Host "=== Backend Server Starting ===" -ForegroundColor Green
Write-Host "API will be available at: http://localhost:5000" -ForegroundColor Cyan
Write-Host "Logging is ENABLED - All requests and responses will be logged" -ForegroundColor Cyan
Write-Host ""
Write-Host "Press Ctrl+C to stop the server" -ForegroundColor Yellow
Write-Host ""

# Start the Flask server
python app.py
