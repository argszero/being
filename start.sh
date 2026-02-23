#!/bin/bash

# Start script for Being system
# Usage: ./start.sh [backend|frontend|all]
# Requires: uv (for Python) and pnpm (for Node.js)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Check if required tools are installed
check_requirements() {
    if ! command -v uv &> /dev/null; then
        echo "Error: uv is not installed. Install it with: curl -LsSf https://astral.sh/uv/install.sh | sh"
        exit 1
    fi

    if ! command -v pnpm &> /dev/null; then
        echo "Error: pnpm is not installed. Install it with: npm install -g pnpm"
        exit 1
    fi
}

start_backend() {
    echo "Starting backend with uv..."
    cd "$SCRIPT_DIR/backend"

    # Create virtual environment if not exists
    if [ ! -d ".venv" ]; then
        echo "Creating virtual environment..."
        uv venv
    fi

    # Install dependencies using uv
    echo "Installing backend dependencies..."
    uv pip install -e .

    # Ensure storage directory exists
    mkdir -p ~/.being

    # Start the backend using uv run
    echo "Backend starting on http://localhost:8000"
    echo "Backend logs: $SCRIPT_DIR/logs/backend.log"
    mkdir -p "$SCRIPT_DIR/logs"
    uv run python main.py > "$SCRIPT_DIR/logs/backend.log" 2>&1 &
    BACKEND_PID=$!
    echo $BACKEND_PID > /tmp/being_backend.pid
}

start_frontend() {
    echo "Starting frontend with pnpm..."
    cd "$SCRIPT_DIR/frontend"

    # Install dependencies using pnpm
    if [ ! -d "node_modules" ]; then
        echo "Installing frontend dependencies..."
        pnpm install
    fi

    # Start the frontend
    echo "Frontend starting on http://localhost:3000"
    echo "Frontend logs: $SCRIPT_DIR/logs/frontend.log"
    pnpm dev > "$SCRIPT_DIR/logs/frontend.log" 2>&1 &
    FRONTEND_PID=$!
    echo $FRONTEND_PID > /tmp/being_frontend.pid
}

stop_services() {
    echo "Stopping services..."
    if [ -f /tmp/being_backend.pid ]; then
        kill $(cat /tmp/being_backend.pid) 2>/dev/null || true
        rm -f /tmp/being_backend.pid
    fi
    if [ -f /tmp/being_frontend.pid ]; then
        kill $(cat /tmp/being_frontend.pid) 2>/dev/null || true
        rm -f /tmp/being_frontend.pid
    fi
}

check_running() {
    local running=0
    local need_stop=0

    # Check PID files
    if [ -f /tmp/being_backend.pid ] && kill -0 $(cat /tmp/being_backend.pid) 2>/dev/null; then
        echo "Backend is already running (PID: $(cat /tmp/being_backend.pid))"
        running=1
        need_stop=1
    fi
    if [ -f /tmp/being_frontend.pid ] && kill -0 $(cat /tmp/being_frontend.pid) 2>/dev/null; then
        echo "Frontend is already running (PID: $(cat /tmp/being_frontend.pid))"
        running=1
        need_stop=1
    fi

    # Check ports (in case PID files are stale or services started manually)
    if command -v lsof &> /dev/null; then
        if lsof -ti:8000 &> /dev/null; then
            echo "Port 8000 (backend) is already in use"
            running=1
            need_stop=1
        fi
        if lsof -ti:3000 &> /dev/null; then
            echo "Port 3000 (frontend) is already in use"
            running=1
            need_stop=1
        fi
    fi

    if [ $need_stop -eq 1 ]; then
        echo ""
        echo "Stopping existing services first..."
        stop_services
        # Also kill any processes using our ports
        if command -v lsof &> /dev/null; then
            lsof -ti:8000 | xargs kill -9 2>/dev/null || true
            lsof -ti:3000 | xargs kill -9 2>/dev/null || true
        fi
        sleep 2
    fi
}

# Trap Ctrl+C to stop services
trap stop_services EXIT

# Check if already running and stop if needed
check_running

# Check requirements first
check_requirements

case "${1:-all}" in
    backend)
        start_backend
        wait
        ;;
    frontend)
        start_frontend
        wait
        ;;
    all)
        start_backend
        sleep 2
        start_frontend
        echo ""
        echo "=========================================="
        echo "Being system is running!"
        echo "Backend:  http://localhost:8000"
        echo "Frontend: http://localhost:3000"
        echo "API Docs: http://localhost:8000/docs"
        echo ""
        echo "View logs:"
        echo "  tail -f $SCRIPT_DIR/logs/backend.log"
        echo "  tail -f $SCRIPT_DIR/logs/frontend.log"
        echo "=========================================="
        wait
        ;;
    *)
        echo "Usage: $0 [backend|frontend|all]"
        exit 1
        ;;
esac
