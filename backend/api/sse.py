"""Server-Sent Events (SSE) endpoints for Being system."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from sse_starlette.sse import EventSourceResponse

from being.perception import PerceptionHistory
from timeline.state_manager import StateManager

sse_router = APIRouter(prefix="/api/sse")

# Global state
storage_base: Optional[Path] = None
state_manager: Optional[StateManager] = None
timeline_schedulers: Optional[dict] = None

# Event queues for each being
being_event_queues: dict[str, asyncio.Queue] = {}


def initialize_sse(base_path: Path, sm: StateManager, schedulers: Optional[dict] = None):
    """Initialize SSE with storage path and state manager."""
    global storage_base, state_manager, timeline_schedulers
    storage_base = base_path
    state_manager = sm
    if schedulers is not None:
        timeline_schedulers = schedulers


class BeingEvent:
    """Event from a Being."""

    def __init__(self, event_type: str, being_id: str, data: dict):
        self.event_type = event_type
        self.being_id = being_id
        self.data = data
        self.timestamp = datetime.utcnow()

    def to_sse_data(self) -> str:
        """Convert to SSE data format."""
        return json.dumps({
            "type": self.event_type,
            "being_id": self.being_id,
            "timestamp": self.timestamp.isoformat(),
            "data": self.data
        })


def publish_event(being_id: str, event_type: str, data: dict) -> None:
    """Publish an event to a Being's queue."""
    queue_key = f"{being_id}"

    if queue_key in being_event_queues:
        event = BeingEvent(event_type, being_id, data)
        try:
            being_event_queues[queue_key].put_nowait(event)
        except asyncio.QueueFull:
            pass


@sse_router.get("/universes/{universe_id}/beings/{being_id}/events")
async def subscribe_to_being(universe_id: str, being_id: str):
    """
    Subscribe to events from a Being.
    Returns Server-Sent Events stream.
    """
    if not state_manager:
        raise HTTPException(status_code=500, detail="SSE not initialized")

    # Verify being exists
    being = state_manager.load_being(being_id, universe_id)
    if not being:
        raise HTTPException(status_code=404, detail="Being not found")

    queue_key = f"{being_id}"

    # Create queue for this connection
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)
    being_event_queues[queue_key] = queue

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            # Send initial connection event
            yield f"data: {json.dumps({'type': 'connected', 'being_id': being_id})}\n\n"

            while True:
                try:
                    # Wait for event with timeout
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"data: {event.to_sse_data()}\n\n"
                except asyncio.TimeoutError:
                    # Send heartbeat
                    yield f"data: {json.dumps({'type': 'heartbeat', 'timestamp': datetime.utcnow().isoformat()})}\n\n"

        except asyncio.CancelledError:
            # Client disconnected
            pass
        finally:
            # Clean up
            if queue_key in being_event_queues and being_event_queues[queue_key] == queue:
                del being_event_queues[queue_key]

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream"
        }
    )


@sse_router.get("/universes/{universe_id}/events")
async def subscribe_to_universe(universe_id: str):
    """
    Subscribe to all events in a Universe.
    Returns Server-Sent Events stream.
    """
    if not state_manager:
        raise HTTPException(status_code=500, detail="SSE not initialized")

    queue_key = f"universe:{universe_id}"

    # Create queue for this connection
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)
    being_event_queues[queue_key] = queue

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            # Send initial connection event
            yield f"data: {json.dumps({'type': 'connected', 'universe_id': universe_id})}\n\n"

            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"data: {event.to_sse_data()}\n\n"
                except asyncio.TimeoutError:
                    yield f"data: {json.dumps({'type': 'heartbeat', 'timestamp': datetime.utcnow().isoformat()})}\n\n"

        except asyncio.CancelledError:
            pass
        finally:
            if queue_key in being_event_queues and being_event_queues[queue_key] == queue:
                del being_event_queues[queue_key]

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream"
        }
    )


@sse_router.get("/universes/{universe_id}/beings/{being_id}/stream")
async def stream_being_updates(universe_id: str, being_id: str, last_beat: int = 0):
    """
    Stream updates from a Being as they occur.
    This includes new perceptions and responses.
    """
    import logging
    logger = logging.getLogger(__name__)

    logger.info(f"[SSE] New connection: universe={universe_id}, being={being_id}, client_last_beat={last_beat}")

    if not state_manager:
        logger.error("[SSE] SSE not initialized")
        raise HTTPException(status_code=500, detail="SSE not initialized")

    being = state_manager.load_being(being_id, universe_id)
    if not being:
        logger.error(f"[SSE] Being not found: {being_id}")
        raise HTTPException(status_code=404, detail="Being not found")

    # Use current timeline beat if available, otherwise fall back to client-provided last_beat
    # This handles the case where history has old high-beat messages but timeline restarted
    current_timeline_beat = last_beat
    if timeline_schedulers and universe_id in timeline_schedulers:
        scheduler = timeline_schedulers[universe_id]
        timeline_beat = scheduler.get_current_beat()
        # If client's last_beat is much higher than timeline, use timeline beat instead
        # This happens when timeline was restarted and history has old high-beat entries
        if last_beat > timeline_beat:
            logger.info(f"[SSE] Client last_beat ({last_beat}) > timeline beat ({timeline_beat}), using timeline beat")
            current_timeline_beat = timeline_beat
        else:
            current_timeline_beat = last_beat

    logger.info(f"[SSE] Being loaded: {being_id}, storage_path={being.storage_path}, effective_last_beat={current_timeline_beat}")

    async def update_generator() -> AsyncGenerator[str, None]:
        current_beat = current_timeline_beat
        last_timestamp = ""
        perception_history = PerceptionHistory(being.storage_path)
        poll_count = 0

        try:
            while True:
                poll_count += 1
                if poll_count <= 5 or poll_count % 10 == 0:  # Log first 5 and every 10th
                    logger.info(f"[SSE] Poll #{poll_count}: checking for new perceptions since beat={current_beat}, timestamp={last_timestamp or 'None'}")

                # Check for new perceptions using composite (beat, timestamp) filtering
                entries = perception_history.read_since(current_beat, last_timestamp if last_timestamp else None)

                if entries:
                    logger.info(f"[SSE] Poll #{poll_count}: Found {len(entries)} new entries")
                    for entry in entries:
                        data = {
                            "type": "perception",
                            "beat": entry.beat,
                            "timestamp": entry.timestamp.isoformat() if entry.timestamp else datetime.utcnow().isoformat(),
                            "perception_type": entry.type,
                            "source": entry.source,
                            "content": entry.content
                        }
                        yield f"data: {json.dumps(data)}\n\n"
                        logger.info(f"[SSE] Sent event: beat={entry.beat}, source={entry.source}, content={str(entry.content)[:50]}...")
                        # Update tracking for composite key
                        if entry.beat > current_beat:
                            current_beat = entry.beat
                            last_timestamp = entry.timestamp.isoformat() if entry.timestamp else ""
                            logger.info(f"[SSE] Updated tracking: new beat={current_beat}, timestamp={last_timestamp}")
                        elif entry.timestamp:
                            entry_ts = entry.timestamp.isoformat()
                            if entry_ts > last_timestamp:
                                last_timestamp = entry_ts
                                logger.info(f"[SSE] Updated timestamp: beat={current_beat}, new timestamp={last_timestamp}")
                elif poll_count <= 5:
                    logger.info(f"[SSE] Poll #{poll_count}: No new entries found")

                # Wait before checking again
                await asyncio.sleep(0.5)

        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        update_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream"
        }
    )
