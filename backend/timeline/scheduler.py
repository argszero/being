"""Timeline scheduler for Beat-based Being orchestration."""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from being.models import Being, BeingStatus
from being.lifecycle import BeingLifecycleManager
from timeline.state_manager import StateManager

if TYPE_CHECKING:
    from .universe import Universe


@dataclass
class BeatInfo:
    """Information about a single Beat."""
    beat_number: int
    universe_id: str
    activated_being: str
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_ms: int = 0
    actions_taken: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'beat_number': self.beat_number,
            'universe_id': self.universe_id,
            'activated_being': self.activated_being,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'duration_ms': self.duration_ms,
            'actions_taken': self.actions_taken
        }


class BeatScheduler:
    """Scheduler for a single Beat cycle."""

    def __init__(self, universe: 'Universe'):
        self.universe = universe
        self.beat_number = 0
        self.being_order: list[str] = []
        self.current_being_index = 0

    def get_next_being(self) -> Optional[str]:
        """Get the ID of the next Being to activate.

        Note: Beat number is managed by TimelineScheduler._execute_beat_cycle()
        per CLAUDE.md design where one beat includes all beings.
        """
        if not self.being_order:
            return None

        being_id = self.being_order[self.current_being_index]
        self.current_being_index = (self.current_being_index + 1) % len(self.being_order)

        return being_id

    def register_being(self, being_id: str) -> None:
        """Register a new Being in the scheduler."""
        if being_id not in self.being_order:
            self.being_order.append(being_id)

    def unregister_being(self, being_id: str) -> None:
        """Unregister a Being from the scheduler."""
        if being_id in self.being_order:
            idx = self.being_order.index(being_id)
            self.being_order.remove(being_id)

            # Adjust current index if needed
            if idx < self.current_being_index:
                self.current_being_index -= 1

            if self.current_being_index >= len(self.being_order):
                self.current_being_index = 0


class TimelineScheduler:
    """
    Timeline orchestrator for Beat-based Being activation.
    - Simple round-robin scheduling
    - Serial execution (only one Being active at a time)
    - No timeout (Beats complete naturally)
    """

    def __init__(self, universe: 'Universe'):
        self.universe = universe
        self.scheduler = BeatScheduler(universe)
        self.running = False
        self.current_beat: Optional[BeatInfo] = None
        self.beat_history: list[BeatInfo] = []
        self.max_history = 1000

        # Callbacks
        self.on_beat_start: Optional[Callable[[BeatInfo], None]] = None
        self.on_beat_end: Optional[Callable[[BeatInfo], None]] = None
        self.on_being_activate: Optional[Callable[[str, int], None]] = None
        self.on_being_freeze: Optional[Callable[[str, int], None]] = None

    def register_being(self, being_id: str, save_state: bool = True) -> None:
        """Register a Being with the scheduler."""
        self.scheduler.register_being(being_id)
        if save_state:
            self._save_state()

    def unregister_being(self, being_id: str, save_state: bool = True) -> None:
        """Unregister a Being from the scheduler."""
        self.scheduler.unregister_being(being_id)
        if save_state:
            self._save_state()

    async def run(self) -> None:
        """Run the timeline scheduler loop.

        Per CLAUDE.md design: One Beat = activate ALL beings in round-robin order.
        Beat N: Being A → Being B → Being C → ... (freeze all)
        Beat N+1: Being A → Being B → Being C → ... (freeze all)
        """
        self.running = True
        self._update_universe_state(is_running=True)

        try:
            while self.running:
                if not self.scheduler.being_order:
                    # No beings registered, wait
                    await asyncio.sleep(0.1)
                    continue

                # Execute one complete Beat cycle (activate all beings)
                await self._execute_beat_cycle()

                # Small yield to prevent CPU spinning
                await asyncio.sleep(0.001)

        finally:
            self.running = False
            self._update_universe_state(is_running=False)

    async def _execute_beat_cycle(self) -> None:
        """
        Execute one complete Beat cycle (activate all beings in round-robin order).

        Per CLAUDE.md: Beat N = Being A → Being B → Being C → ... (freeze all)
        """
        import logging
        logger = logging.getLogger(__name__)

        beat_number = self.scheduler.beat_number

        # Log beat start
        logger.info(f"[Beat {beat_number}] Starting beat cycle for universe {self.universe.id}")

        # Create Beat info
        self.current_beat = BeatInfo(
            beat_number=beat_number,
            universe_id=self.universe.id,
            activated_being="",
            start_time=datetime.utcnow()
        )

        # Notify beat start
        if self.on_beat_start:
            try:
                self.on_beat_start(self.current_beat)
            except Exception as e:
                print(f"Error in on_beat_start callback: {e}")

        try:
            # Activate all beings in order for this beat
            for being_id in self.scheduler.being_order:
                if not self.running:
                    break

                logger.debug(f"[Beat {beat_number}] Activating being: {being_id}")
                await self._activate_single_being(being_id, beat_number)
                self.current_beat.actions_taken.append(f"activated_{being_id}")

        except Exception as e:
            print(f"Error during Beat {beat_number}: {e}")
            self.current_beat.actions_taken.append(f"error: {str(e)}")

        finally:
            # Finalize Beat
            self.current_beat.end_time = datetime.utcnow()
            duration = (self.current_beat.end_time - self.current_beat.start_time)
            self.current_beat.duration_ms = int(duration.total_seconds() * 1000)

            # Ensure minimum beat duration of 3 seconds
            MIN_BEAT_DURATION_MS = 3000
            if self.current_beat.duration_ms < MIN_BEAT_DURATION_MS:
                wait_ms = MIN_BEAT_DURATION_MS - self.current_beat.duration_ms
                logger.info(f"[Beat {beat_number}] Beat completed in {self.current_beat.duration_ms}ms, waiting {wait_ms}ms to meet minimum duration")
                await asyncio.sleep(wait_ms / 1000)
                self.current_beat.duration_ms = MIN_BEAT_DURATION_MS

            # Log beat end
            beings_activated = len(self.scheduler.being_order)
            logger.info(f"[Beat {beat_number}] Completed. Duration: {self.current_beat.duration_ms}ms, Beings activated: {beings_activated}")

            # Notify beat end
            if self.on_beat_end:
                try:
                    self.on_beat_end(self.current_beat)
                except Exception as e:
                    print(f"Error in on_beat_end callback: {e}")

            # Store Beat history
            self.beat_history.append(self.current_beat)
            if len(self.beat_history) > self.max_history:
                self.beat_history = self.beat_history[-self.max_history:]

            # Increment beat number after all beings have been activated
            self.scheduler.beat_number += 1

            self._save_state()
            self.current_beat = None

    async def _activate_single_being(self, being_id: str, beat_number: int) -> None:
        """Activate a single Being during a Beat cycle."""
        import logging
        logger = logging.getLogger(__name__)

        # Log being activation
        logger.info(f"[Beat {beat_number}] Activating being: {being_id}")

        # Notify being activation
        if self.on_being_activate:
            try:
                self.on_being_activate(being_id, beat_number)
            except Exception as e:
                print(f"Error in on_being_activate callback: {e}")

        try:
            # Execute the actual Being lifecycle
            await self._execute_being_lifecycle(being_id, beat_number)

        except Exception as e:
            print(f"Error during Beat {beat_number} for Being {being_id}: {e}")

        finally:
            # Log being freeze
            logger.info(f"[Beat {beat_number}] Freezing being: {being_id}")

            # Notify being freeze
            if self.on_being_freeze:
                try:
                    self.on_being_freeze(being_id, beat_number)
                except Exception as e:
                    print(f"Error in on_being_freeze callback: {e}")

    async def _execute_being_lifecycle(self, being_id: str, beat_number: int) -> None:
        """Execute the full Being lifecycle for one Beat."""
        import logging
        logger = logging.getLogger(__name__)

        # Load the Being
        state_manager = StateManager(self.universe.storage_path.parent.parent)
        being = state_manager.load_being(being_id, self.universe.id)

        if not being:
            logger.warning(f"[Beat {beat_number}] Being {being_id} not found, removing from scheduler")
            # Remove from scheduler to prevent future attempts
            if being_id in self.scheduler.being_order:
                self.scheduler.being_order.remove(being_id)
                self._save_state()
            return

        logger.info(f"[Beat {beat_number}] Loading lifecycle manager for {being_id}")

        # Create lifecycle manager
        lifecycle = BeingLifecycleManager(being, self)

        try:
            # Activate the Being
            logger.info(f"[Beat {beat_number}] Activating lifecycle for {being_id}")
            await lifecycle.activate(beat_number)

            # Execute the Beat
            logger.info(f"[Beat {beat_number}] Executing beat for {being_id}")
            await lifecycle.execute_beat()

            # Freeze the Being
            logger.info(f"[Beat {beat_number}] Freezing lifecycle for {being_id}")
            await lifecycle.freeze()

            # Save the Being state
            state_manager.save_being_state(being)

        except Exception as e:
            print(f"Error executing Being {being_id} lifecycle: {e}")
            being.state.status = BeingStatus.ERROR
            state_manager.save_being_state(being)

    def stop(self) -> None:
        """Stop the timeline scheduler."""
        self.running = False

    def _save_state(self) -> None:
        """Save the scheduler state to Universe storage."""
        timeline_path = self.universe.get_timeline_path()
        timeline_path.mkdir(parents=True, exist_ok=True)

        state_file = timeline_path / 'scheduler_state.json'
        with open(state_file, 'w') as f:
            json.dump({
                'beat_number': self.scheduler.beat_number,
                'being_order': self.scheduler.being_order,
                'current_being_index': self.scheduler.current_being_index,
                'running': self.running
            }, f, indent=2)

    def load_state(self) -> None:
        """Load the scheduler state from Universe storage."""
        timeline_path = self.universe.get_timeline_path()
        state_file = timeline_path / 'scheduler_state.json'

        if state_file.exists():
            with open(state_file, 'r') as f:
                data = json.load(f)

            self.scheduler.beat_number = data.get('beat_number', 0)
            self.scheduler.being_order = data.get('being_order', [])
            self.scheduler.current_being_index = data.get('current_being_index', 0)
            self.running = data.get('running', False)

    def _update_universe_state(self, is_running: bool) -> None:
        """Update the Universe's timeline state."""
        self.universe.timeline_state['is_running'] = is_running
        self.universe.timeline_state['current_beat'] = self.scheduler.beat_number
        self.universe.timeline_state['active_being'] = (
            self.current_beat.activated_being if self.current_beat else None
        )
        self.universe.timeline_state['being_order'] = self.scheduler.being_order
        self.universe.save_config()

    def get_current_beat(self) -> int:
        """Get the current Beat number."""
        return self.scheduler.beat_number

    def get_being_order(self) -> list[str]:
        """Get the order of Being activation."""
        return self.scheduler.being_order.copy()
