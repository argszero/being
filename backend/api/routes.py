"""HTTP API routes for Being system."""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel

from config.loader import get_config_loader
from timeline.universe import UniverseManager, Universe
from timeline.state_manager import StateManager
from timeline.scheduler import TimelineScheduler
from being.perception import MessageDistributor

router = APIRouter(prefix="/api")

# Global state
storage_base: Optional[Path] = None
universe_manager: Optional[UniverseManager] = None
state_manager: Optional[StateManager] = None
timeline_schedulers: dict[str, TimelineScheduler] = {}


def initialize_api(base_path: Path, schedulers: dict[str, TimelineScheduler] = None):
    """Initialize the API with storage path."""
    global storage_base, universe_manager, state_manager, timeline_schedulers
    storage_base = base_path
    universe_manager = UniverseManager(storage_base)
    state_manager = StateManager(storage_base)
    if schedulers is not None:
        timeline_schedulers = schedulers


# Request/Response models
class CreateUniverseRequest(BaseModel):
    name: str
    description: str = ""


class CreateBeingRequest(BaseModel):
    being_id: str
    config_id: str = "assistant"


class SendMessageRequest(BaseModel):
    content: str
    user_id: str = "default_user"
    conversation_id: Optional[str] = None


class UniverseResponse(BaseModel):
    id: str
    name: str
    description: str
    created_at: str
    timeline_state: dict


class BeingResponse(BaseModel):
    id: str
    universe_id: str
    status: str
    current_beat: int
    config: dict


class MessageResponse(BaseModel):
    message_id: str
    beat: int
    timestamp: str
    content: str


# Universe endpoints
@router.post("/universes", response_model=UniverseResponse)
async def create_universe(request: CreateUniverseRequest):
    """Create a new Universe."""
    if not universe_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universe = universe_manager.create_universe(request.name, request.description)
    return UniverseResponse(
        id=universe.id,
        name=universe.name,
        description=universe.description,
        created_at=universe.created_at.isoformat(),
        timeline_state=universe.timeline_state
    )


@router.get("/universes")
async def list_universes():
    """List all Universes."""
    if not universe_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universes = universe_manager.list_universes()
    return [
        {
            "id": u.id,
            "name": u.name,
            "description": u.description,
            "created_at": u.created_at.isoformat(),
            "timeline_state": u.timeline_state
        }
        for u in universes
    ]


@router.get("/universes/{universe_id}")
async def get_universe(universe_id: str):
    """Get a Universe by ID."""
    if not universe_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universe = universe_manager.get_universe(universe_id)
    if not universe:
        raise HTTPException(status_code=404, detail="Universe not found")

    return {
        "id": universe.id,
        "name": universe.name,
        "description": universe.description,
        "created_at": universe.created_at.isoformat(),
        "timeline_state": universe.timeline_state
    }


@router.delete("/universes/{universe_id}")
async def delete_universe_endpoint(universe_id: str):
    """Delete a Universe and all its data."""
    if not universe_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    # Check if universe exists
    universe = universe_manager.get_universe(universe_id)
    if not universe:
        raise HTTPException(status_code=404, detail="Universe not found")

    # Stop timeline if running
    if universe_id in timeline_schedulers:
        scheduler = timeline_schedulers[universe_id]
        scheduler.stop()
        del timeline_schedulers[universe_id]

    # Delete universe
    success = universe_manager.delete_universe(universe_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete universe")

    return {
        "universe_id": universe_id,
        "status": "deleted"
    }


# Being endpoints
@router.post("/universes/{universe_id}/beings", response_model=BeingResponse)
async def create_being(universe_id: str, request: CreateBeingRequest):
    """Create a new Being in a Universe."""
    if not universe_manager or not state_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universe = universe_manager.get_universe(universe_id)
    if not universe:
        raise HTTPException(status_code=404, detail="Universe not found")

    try:
        being = state_manager.create_being(request.being_id, universe_id, request.config_id)

        # Register with timeline scheduler if running
        if universe_id in timeline_schedulers:
            timeline_schedulers[universe_id].register_being(request.being_id)

        return BeingResponse(
            id=being.id,
            universe_id=being.universe_id,
            status=being.state.status.name,
            current_beat=being.state.current_beat,
            config={
                "display_name": request.config_id,
                "config_id": request.config_id
            }
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/universes/{universe_id}/beings")
async def list_beings(universe_id: str):
    """List all Beings in a Universe."""
    if not universe_manager or not state_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universe = universe_manager.get_universe(universe_id)
    if not universe:
        raise HTTPException(status_code=404, detail="Universe not found")

    being_ids = state_manager.list_beings(universe_id)
    beings = []

    for being_id in being_ids:
        being = state_manager.load_being(being_id, universe_id)
        if being:
            beings.append({
                "id": being.id,
                "status": being.state.status.name,
                "current_beat": being.state.current_beat,
                "active_conversations": being.state.active_conversations
            })

    return beings


@router.get("/universes/{universe_id}/beings/{being_id}")
async def get_being(universe_id: str, being_id: str):
    """Get a Being by ID."""
    if not state_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    being = state_manager.load_being(being_id, universe_id)
    if not being:
        raise HTTPException(status_code=404, detail="Being not found")

    return {
        "id": being.id,
        "universe_id": being.universe_id,
        "status": being.state.status.name,
        "current_beat": being.state.current_beat,
        "last_processed_beat": being.state.last_processed_beat,
        "active_conversations": being.state.active_conversations,
        "current_goals": being.state.current_goals
    }


# Message endpoints
@router.post("/universes/{universe_id}/beings/{being_id}/messages", response_model=MessageResponse)
async def send_message(universe_id: str, being_id: str, request: SendMessageRequest):
    """Send a message to a Being."""
    if not state_manager or not universe_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universe = universe_manager.get_universe(universe_id)
    if not universe:
        raise HTTPException(status_code=404, detail="Universe not found")

    being = state_manager.load_being(being_id, universe_id)
    if not being:
        raise HTTPException(status_code=404, detail="Being not found")

    # Get current beat from Timeline
    import logging
    logger = logging.getLogger(__name__)

    current_beat = 1
    if universe_id in timeline_schedulers:
        # Per CLAUDE.md: Timeline maintains global beat counter
        # Messages should be written to current beat (will be processed in this beat cycle)
        current_beat = timeline_schedulers[universe_id].get_current_beat()
        logger.info(f"[send_message] universe_id={universe_id}, timeline_beat={current_beat}")
    else:
        # Fallback if timeline not running
        current_beat = being.state.current_beat + 1
        logger.info(f"[send_message] Timeline not running, using fallback beat: {current_beat}")

    # Distribute message
    distributor = MessageDistributor(storage_base, current_beat)
    message = distributor.send_user_message(
        user_id=request.user_id,
        being_id=being_id,
        universe_id=universe_id,
        content=request.content,
        context={"conversation_id": request.conversation_id}
    )

    return MessageResponse(
        message_id=message.id,
        beat=message.beat,
        timestamp=message.timestamp.isoformat(),
        content=message.content
    )


@router.get("/universes/{universe_id}/beings/{being_id}/perceptions")
async def get_perceptions(universe_id: str, being_id: str, since_beat: int = Query(0)):
    """Get perceptions for a Being since a given beat.

    Returns all unprocessed perceptions from beats >= since_beat.
    """
    if not state_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    being = state_manager.load_being(being_id, universe_id)
    if not being:
        raise HTTPException(status_code=404, detail="Being not found")

    from being.perception import PerceptionHistory

    history = PerceptionHistory(being.storage_path)

    # Read all unprocessed beats
    unprocessed = history.read_unprocessed_beats()

    # Filter by since_beat and flatten
    entries = []
    for beat, perceptions in sorted(unprocessed.items()):
        if beat >= since_beat:
            entries.extend(perceptions)

    return {
        "being_id": being_id,
        "since_beat": since_beat,
        "count": len(entries),
        "perceptions": [
            {
                "id": e.id,
                "beat": e.beat,
                "timestamp": e.timestamp.isoformat(),
                "type": e.type,
                "source": e.source,
                "content": e.content
            }
            for e in entries
        ]
    }


# Timeline control endpoints
@router.post("/universes/{universe_id}/timeline/start")
async def start_timeline(universe_id: str, background_tasks: BackgroundTasks):
    """Start the Timeline for a Universe."""
    if not universe_manager:
        raise HTTPException(status_code=500, detail="API not initialized")

    universe = universe_manager.get_universe(universe_id)
    if not universe:
        raise HTTPException(status_code=404, detail="Universe not found")

    if universe_id in timeline_schedulers and timeline_schedulers[universe_id].running:
        raise HTTPException(status_code=400, detail="Timeline already running")

    # Create scheduler
    scheduler = TimelineScheduler(universe)

    # Register all beings
    if state_manager:
        being_ids = state_manager.list_beings(universe_id)
        for being_id in being_ids:
            scheduler.register_being(being_id)

    # Load state if exists
    scheduler.load_state()

    timeline_schedulers[universe_id] = scheduler

    # Start in background
    background_tasks.add_task(scheduler.run)

    return {
        "universe_id": universe_id,
        "status": "started",
        "current_beat": scheduler.get_current_beat(),
        "being_order": scheduler.get_being_order()
    }


@router.post("/universes/{universe_id}/timeline/stop")
async def stop_timeline(universe_id: str):
    """Stop the Timeline for a Universe."""
    if universe_id not in timeline_schedulers:
        raise HTTPException(status_code=404, detail="Timeline not running")

    scheduler = timeline_schedulers[universe_id]
    scheduler.stop()

    return {
        "universe_id": universe_id,
        "status": "stopped",
        "current_beat": scheduler.get_current_beat()
    }


@router.get("/universes/{universe_id}/timeline/status")
async def get_timeline_status(universe_id: str):
    """Get Timeline status for a Universe."""
    if universe_id not in timeline_schedulers:
        # Try to get from universe config
        if universe_manager:
            universe = universe_manager.get_universe(universe_id)
            if universe:
                return {
                    "universe_id": universe_id,
                    "running": False,
                    "current_beat": universe.timeline_state.get('current_beat', 0),
                    "being_order": universe.timeline_state.get('being_order', [])
                }
        raise HTTPException(status_code=404, detail="Timeline not found")

    scheduler = timeline_schedulers[universe_id]
    return {
        "universe_id": universe_id,
        "running": scheduler.running,
        "current_beat": scheduler.get_current_beat(),
        "being_order": scheduler.get_being_order()
    }


# Health check
@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}
