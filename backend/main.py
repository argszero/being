"""FastAPI main application for Being system."""

import os
import sys
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router, initialize_api
from api.sse import sse_router, initialize_sse
from config.loader import get_config_loader
from config.system import StorageConfig
from timeline.state_manager import StateManager
from timeline.universe import UniverseManager
from timeline.scheduler import TimelineScheduler

# Configure logging - will be properly configured when uvicorn starts
logger = logging.getLogger(__name__)

# Get storage path from config or environment
storage_base = Path(os.environ.get("BEING_STORAGE_PATH", "~/.being")).expanduser()

# Global timeline schedulers (shared with API routes)
timeline_schedulers: dict[str, TimelineScheduler] = {}

# Initialize components
def init_components():
    """Initialize all system components."""
    # Load configuration
    config_loader = get_config_loader()
    config_loader.load_all()

    # Get storage path from config if available
    system_config = config_loader.get_system_config()
    global storage_base
    storage_base = system_config.storage.get_expanded_base_path()

    # Ensure storage directory exists
    storage_base.mkdir(parents=True, exist_ok=True)

    # Initialize API and SSE (pass timeline_schedulers)
    initialize_api(storage_base, timeline_schedulers)
    state_manager = StateManager(storage_base)
    # Pass timeline_schedulers to SSE so it can access current beat from schedulers
    initialize_sse(storage_base, state_manager, timeline_schedulers)

    return state_manager

async def run_timeline_scheduler(universe_id: str, scheduler: TimelineScheduler):
    """Run timeline scheduler in background."""
    try:
        await scheduler.run()
    except Exception as e:
        logger.error(f"Timeline scheduler error for {universe_id}: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    print("Starting Being system...")
    state_manager = init_components()

    # Discover and start timelines for all universes
    universe_manager = UniverseManager(storage_base)
    for universe in universe_manager.list_universes():
        # Create and configure scheduler
        scheduler = TimelineScheduler(universe)

        # Load state FIRST (before registering beings) to restore beat_number
        scheduler.load_state()

        # Register all beings (this will add to being_order but beat_number is already restored)
        # Pass save_state=False to avoid overwriting the loaded beat_number
        being_ids = state_manager.list_beings(universe.id)
        for being_id in being_ids:
            scheduler.register_being(being_id, save_state=False)

        # Store in global dict (shared with API)
        timeline_schedulers[universe.id] = scheduler

        # Start scheduler in background task
        asyncio.create_task(run_timeline_scheduler(universe.id, scheduler))
        print(f"Started timeline for universe {universe.id} with beings: {being_ids}")

    print(f"Storage path: {storage_base}")
    print("Being system ready!")

    yield

    # Shutdown
    print("Shutting down Being system...")
    for scheduler in timeline_schedulers.values():
        scheduler.stop()

# Create FastAPI app
app = FastAPI(
    title="Being API",
    description="API for the Being system - AI entities with memory and perception",
    version="0.1.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(router)
app.include_router(sse_router)

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Being API",
        "version": "0.1.0",
        "status": "running"
    }

if __name__ == "__main__":
    import uvicorn
    from uvicorn.config import LOGGING_CONFIG

    # Configure uvicorn logging to include our custom loggers
    LOGGING_CONFIG["formatters"]["default"]["fmt"] = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    LOGGING_CONFIG["formatters"]["access"]["fmt"] = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # Add our loggers to uvicorn config
    for logger_name in ["being", "being.llm_client", "timeline.scheduler", "api.routes", "api.sse"]:
        LOGGING_CONFIG["loggers"][logger_name] = {"handlers": ["default"], "level": "INFO"}

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_config=LOGGING_CONFIG
    )
