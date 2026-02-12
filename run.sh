#!/bin/bash

# Script to run the network monitoring application locally (without Docker)
# Useful for development and macOS users

set -e

echo "🚀 Starting Network Monitoring Application..."

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is not installed. Please install Python 3.11 or later."
    exit 1
fi

# Check if Node.js is installed
if ! command -v node &> /dev/null; then
    echo "❌ Node.js is not installed. Please install Node.js 18 or later."
    exit 1
fi

# Install Python dependencies if needed
if [ ! -d "venv" ]; then
    echo "📦 Creating Python virtual environment..."
    python3 -m venv venv
fi

echo "📦 Installing Python dependencies..."
source venv/bin/activate
pip install -q -r requirements.txt

# Build frontend if needed
if [ ! -d "frontend/dist" ]; then
    echo "📦 Building frontend..."
    cd frontend
    npm install
    npm run build
    cd ..
fi

# Start the backend server
echo "✅ Starting server on http://localhost:8000"
echo "🌐 Open your browser to http://localhost:8000"
echo ""
echo "⚠️  Note: For per-device bandwidth monitoring, packet capture requires root privileges."
echo "   If you want to monitor bandwidth for all devices, run with:"
echo "   sudo python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"
echo ""
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

