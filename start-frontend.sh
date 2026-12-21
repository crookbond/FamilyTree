#!/bin/bash
# Family Tree Frontend Startup Script
# Run this from WSL in the project root directory

echo "=== Starting Family Tree Frontend ==="
echo ""

# Navigate to frontend directory
cd frontend

# Check if node_modules exists
if [ ! -d "node_modules" ]; then
    echo "Installing dependencies..."
    npm install
fi

echo ""
echo "=== Frontend Server Starting ==="
echo "Frontend will be available at: http://localhost:3000"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Start the Vite dev server
npm run dev
