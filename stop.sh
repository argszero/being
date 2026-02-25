#!/bin/bash

# Stop script for Being system
# Usage: ./stop.sh [backend|frontend|all]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

stop_backend() {
    echo "Stopping backend..."
    if [ -f /tmp/being_backend.pid ]; then
        local pid=$(cat /tmp/being_backend.pid)
        if kill -0 $pid 2>/dev/null; then
            kill $pid
            echo "Backend stopped (PID: $pid)"
        else
            echo "Backend was not running"
        fi
        rm -f /tmp/being_backend.pid
    else
        # Try to find and kill by port
        if command -v lsof &> /dev/null; then
            local pids=$(lsof -ti:8000 2>/dev/null || true)
            if [ -n "$pids" ]; then
                echo "Found backend processes on port 8000: $pids"
                echo "$pids" | xargs kill -9 2>/dev/null || true
                echo "Backend stopped"
            else
                echo "Backend is not running"
            fi
        else
            echo "Backend is not running (no PID file)"
        fi
    fi
}

stop_frontend() {
    echo "Stopping frontend..."
    if [ -f /tmp/being_frontend.pid ]; then
        local pid=$(cat /tmp/being_frontend.pid)
        if kill -0 $pid 2>/dev/null; then
            kill $pid
            echo "Frontend stopped (PID: $pid)"
        else
            echo "Frontend was not running"
        fi
        rm -f /tmp/being_frontend.pid
    else
        # Try to find and kill by port
        if command -v lsof &> /dev/null; then
            local pids=$(lsof -ti:3000 2>/dev/null || true)
            if [ -n "$pids" ]; then
                echo "Found frontend processes on port 3000: $pids"
                echo "$pids" | xargs kill -9 2>/dev/null || true
                echo "Frontend stopped"
            else
                echo "Frontend is not running"
            fi
        else
            echo "Frontend is not running (no PID file)"
        fi
    fi
}

stop_all() {
    stop_backend
    stop_frontend
    echo ""
    echo "=========================================="
    echo "All services stopped!"
    echo "=========================================="
}

case "${1:-all}" in
    backend)
        stop_backend
        ;;
    frontend)
        stop_frontend
        ;;
    all)
        stop_all
        ;;
    *)
        echo "Usage: $0 [backend|frontend|all]"
        exit 1
        ;;
esac
