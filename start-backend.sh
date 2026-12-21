#!/bin/bash
# Family Tree Backend Startup Script
# Run this from WSL in the project root directory

echo "=== Starting Family Tree Backend ==="
echo ""

# Navigate to backend directory
cd backend

# Check if virtual environment exists
if [ -d ".venv" ]; then
    echo "Activating virtual environment..."
    source .venv/bin/activate
elif [ -d "venv" ]; then
    echo "Activating virtual environment..."
    source venv/bin/activate
else
    echo "Creating virtual environment..."
    python3 -m venv .venv
    source .venv/bin/activate

    echo "Installing dependencies..."
    pip install -r requirements.txt
fi

echo ""
echo "=== Initializing Database ==="
echo ""

# Run database initialization
python3 init_db.py

if [ $? -ne 0 ]; then
    echo ""
    echo "Database initialization failed!"
    echo "Please make sure Neo4j is running and check your connection settings in backend/.env"
    echo ""
    read -p "Press Enter to exit"
    exit 1
fi

echo ""
echo "=== Backend Server Starting ==="
echo "API will be available at: http://localhost:5000"
echo "Logging is ENABLED - All requests and responses will be logged"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Start the Flask server
python3 app.py
