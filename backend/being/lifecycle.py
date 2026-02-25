"""Being lifecycle management - Activation and Freeze protocol."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from config.loader import get_config_loader
from .identity import IdentityCore
from .memory import HexMemoryTree, CompressionEngine, FastDecayRule, MediumDecayRule, SlowDecayRule
from .models import Being, BeingState, BeingStatus, BeatContext, PerceptionEntry
from .llm_client import LLMClient, BeingLLM

if TYPE_CHECKING:
    from timeline.scheduler import TimelineScheduler


class BeingLifecycleManager:
    """
    Manages the Being lifecycle:
    - Activation (loading from frozen state)
    - Beat execution (perception -> decision -> action -> memory update)
    - Freeze (saving to storage)
    """

    def __init__(self, being: Being, scheduler: 'TimelineScheduler'):
        self.being = being
        self.scheduler = scheduler
        self.config_loader = get_config_loader()

        # Load Being configuration
        self.config = self.config_loader.get_being_config(
            being.config_path.stem if being.config_path else "assistant"
        )

        # Initialize LLM client first (needed for memory layers)
        models_config = self.config_loader.get_models_config()
        model_config = models_config.get_model(
            self.config.model_configuration.primary_model if self.config else "moonshot-kimi"
        )
        if model_config:
            api_key = model_config.api_key or os.environ.get("MOONSHOT_API_KEY")
            base_llm_client = LLMClient(
                base_url=model_config.base_url or "https://api.moonshot.cn/v1",
                api_key=api_key,
                model=model_config.model_name or "kimi-k2.5"
            )
            self.llm_client = BeingLLM(base_llm_client)
        else:
            # Fallback to environment variables
            base_llm_client = LLMClient(
                base_url=os.environ.get("LLM_BASE_URL", "https://api.moonshot.cn/v1"),
                api_key=os.environ.get("MOONSHOT_API_KEY"),
                model=os.environ.get("LLM_MODEL", "kimi-k2.5")
            )
            self.llm_client = BeingLLM(base_llm_client)

        # Get primary language from being state (default to Chinese)
        primary_language = being.state.primary_language or "zh"

        # Initialize memory layers using HexMemoryTree
        memory_path = being.get_memory_path("")
        perception_history_path = being.storage_path / "perception_history"

        # Simple Memory: Fast decay, updates every 16 beats
        simple_compression = CompressionEngine(
            FastDecayRule(primary_language=primary_language),
            llm_client=base_llm_client,
            model_name="speed-model"
        )
        self.simple_memory = HexMemoryTree(
            storage_path=memory_path / 'simple',
            compression_engine=simple_compression,
            perception_history_path=perception_history_path
        )

        # Complex Memory: Medium decay, updates every 256 beats
        complex_compression = CompressionEngine(
            MediumDecayRule(primary_language=primary_language),
            llm_client=base_llm_client,
            model_name="quality-model"
        )
        self.complex_memory = HexMemoryTree(
            storage_path=memory_path / 'complex',
            compression_engine=complex_compression,
            perception_history_path=perception_history_path
        )

        # Eternal Memory: Slow decay, LLM-triggered
        eternal_compression = CompressionEngine(
            SlowDecayRule(primary_language=primary_language),
            llm_client=base_llm_client,
            model_name="quality-model"
        )
        self.eternal_memory = HexMemoryTree(
            storage_path=memory_path / 'eternal',
            compression_engine=eternal_compression,
            perception_history_path=perception_history_path
        )

        # Identity core
        self.identity = IdentityCore(
            being_id=being.id,
            core_personality=self.config.identity_configuration.core_personality if self.config else "",
            ethical_boundaries=self.config.identity_configuration.ethical_boundaries if self.config else "",
            primary_goals=self.config.identity_configuration.primary_goals if self.config else [],
            communication_style=self.config.identity_configuration.communication_style if self.config else ""
        )

        # Beat state
        self.current_beat_context: Optional[BeatContext] = None

    async def activate(self, beat_number: int) -> BeatContext:
        """
        Activate the Being for a Beat.
        1. Load memory layers
        2. Read new perceptions
        3. Prepare context
        """
        import logging
        logger = logging.getLogger(__name__)

        logger.info(f"[Beat {beat_number}] === PHASE 1: ACTIVATION ===")
        self.being.state.status = BeingStatus.ACTIVATING
        self.being.state.current_beat = beat_number
        logger.info(f"[Beat {beat_number}] Status changed to ACTIVATING")

        # Load memory layers
        logger.info(f"[Beat {beat_number}] Loading memory layers...")
        self.simple_memory.load()
        logger.info(f"[Beat {beat_number}] Simple Memory loaded")
        self.complex_memory.load()
        logger.info(f"[Beat {beat_number}] Complex Memory loaded")
        self.eternal_memory.load()
        logger.info(f"[Beat {beat_number}] Eternal Memory loaded")

        # Update identity from memory roots
        logger.info(f"[Beat {beat_number}] Updating identity from memory roots...")
        self.identity.update_from_simple_memory(self.simple_memory.get_root_content())
        self.identity.update_from_complex_memory(self.complex_memory.get_root_content())
        self.identity.update_from_eternal_memory(self.eternal_memory.get_root_content())
        logger.info(f"[Beat {beat_number}] Identity updated")

        # Read new perceptions since last processed beat
        logger.info(f"[Beat {beat_number}] Reading perception history...")
        new_perceptions = self._read_new_perceptions()
        logger.info(f"[Beat {beat_number}] Read {len(new_perceptions)} new perceptions")

        # Create beat context
        logger.info(f"[Beat {beat_number}] Assembling context for LLM...")
        self.current_beat_context = BeatContext(
            beat_number=beat_number,
            new_perceptions=new_perceptions,
            memory_context={
                'simple_summary': self.simple_memory.get_root_content(),
                'complex_summary': self.complex_memory.get_root_content(),
                'eternal_summary': self.eternal_memory.get_root_content(),
                'identity': self.identity.get_identity_context()
            }
        )
        logger.info(f"[Beat {beat_number}] Context assembled")

        self.being.state.status = BeingStatus.ACTIVE
        self.being.state.last_processed_beat = beat_number
        logger.info(f"[Beat {beat_number}] Status changed to ACTIVE")

        return self.current_beat_context

    def _read_new_perceptions(self) -> list[PerceptionEntry]:
        """Read new perceptions from perception history.

        Per CLAUDE.md: Being reads all unprocessed perceptions from perception history.
        Uses per-beat folder structure with 'processed' marker files to track state.
        """
        from .perception import PerceptionHistory

        history = PerceptionHistory(self.being.storage_path)

        # Read all unprocessed beats
        unprocessed = history.read_unprocessed_beats()

        # Flatten all perceptions from unprocessed beats
        perceptions = []
        for beat, beat_perceptions in sorted(unprocessed.items()):
            perceptions.extend(beat_perceptions)

        return perceptions

    _call_count = 0  # Class-level counter

    async def execute_beat(self) -> None:
        """
        Execute the Beat:
        1. Process perceptions
        2. Make decision (using LLM if configured)
        3. Execute response (tool call or message)
        4. Update memory
        """
        import logging
        logger = logging.getLogger(__name__)

        # Track calls
        BeingLifecycleManager._call_count += 1
        count = BeingLifecycleManager._call_count

        if not self.current_beat_context:
            raise RuntimeError("Being not activated")

        beat_number = self.current_beat_context.beat_number
        new_perceptions_count = len(self.current_beat_context.new_perceptions)

        logger.info(f"[Beat {beat_number}] === PHASE 2: EXECUTION (call #{count}) ===")

        # Phase 2a: Ensure leaf nodes exist for this beat
        # (Leaf nodes are references to perception_history, content is read on-demand)
        # Every beat gets a leaf node, regardless of whether it has perceptions
        logger.info(f"[Beat {beat_number}] Processing {new_perceptions_count} new perceptions into memory trees...")

        # Create leaf node for current beat (even if no perceptions)
        logger.info(f"[Beat {beat_number}] Creating leaf nodes for beat {beat_number}...")
        simple_leaf = self.simple_memory.get_or_create_leaf(beat_number)
        complex_leaf = self.complex_memory.get_or_create_leaf(beat_number)
        eternal_leaf = self.eternal_memory.get_or_create_leaf(beat_number)
        logger.info(f"[Beat {beat_number}] Leaf nodes created: simple={simple_leaf.node_path}, complex={complex_leaf.node_path}, eternal={eternal_leaf.node_path}")

        for perception in self.current_beat_context.new_perceptions:
            content = self._format_perception(perception)
            logger.debug(f"[Beat {beat_number}]   - Processed perception from {perception.source}: {content[:50]}...")
        logger.info(f"[Beat {beat_number}] Perceptions processed")

        # Phase 2b: Check and update Simple Memory tree (every 16 beats)
        if self._should_update_simple_memory(self.current_beat_context.beat_number):
            logger.info(f"[Beat {beat_number}] Simple Memory update triggered (every 16 beats)")
            logger.info(f"[Beat {beat_number}] Updating Simple Memory tree (speed model)...")
            # Compress unprocessed leaves
            compression_results = await self.simple_memory.update_tree(self.current_beat_context.beat_number)
            if compression_results:
                logger.info(f"[Beat {beat_number}] Simple Memory tree updated with {len(compression_results)} compression operations")
            else:
                logger.info(f"[Beat {beat_number}] Simple Memory tree updated (no compression needed)")
        else:
            logger.debug(f"[Beat {beat_number}] Simple Memory update skipped (not at 16-beat boundary)")

        # Phase 2c: Check and update Complex Memory (every 256 beats)
        if self._should_update_complex_memory(self.current_beat_context.beat_number):
            logger.info(f"[Beat {beat_number}] Complex Memory update triggered (every 256 beats)")
            logger.info(f"[Beat {beat_number}] Updating Complex Memory tree (quality model)...")
            compression_results = await self.complex_memory.update_tree(self.current_beat_context.beat_number)
            if compression_results:
                logger.info(f"[Beat {beat_number}] Complex Memory tree updated with {len(compression_results)} compression operations")
            else:
                logger.info(f"[Beat {beat_number}] Complex Memory tree updated (no compression needed)")
        else:
            logger.debug(f"[Beat {beat_number}] Complex Memory update skipped (not at 256-beat boundary)")

        # Phase 2d: Mark beats as processed
        if self.current_beat_context.new_perceptions:
            from .perception import PerceptionHistory
            history = PerceptionHistory(self.being.storage_path)

            # Get unique beats from perceptions
            processed_beats = set(p.beat for p in self.current_beat_context.new_perceptions)
            for beat in processed_beats:
                history.mark_beat_processed(beat)
                logger.info(f"[Beat {beat_number}] Marked beat {beat} as processed")

        # Phase 2e: LLM decision making
        if self.current_beat_context.new_perceptions:
            logger.info(f"[Beat {beat_number}] Making decision using LLM...")
            logger.info(f"[Beat {beat_number}] Context summary:")
            logger.info(f"[Beat {beat_number}]   - Eternal Memory: {len(self.eternal_memory.get_root_content() or '')} chars")
            logger.info(f"[Beat {beat_number}]   - Complex Memory: {len(self.complex_memory.get_root_content() or '')} chars")
            logger.info(f"[Beat {beat_number}]   - Simple Memory: {len(self.simple_memory.get_root_content() or '')} chars")
            logger.info(f"[Beat {beat_number}]   - New perceptions: {new_perceptions_count}")
            await self._generate_and_send_response()
        else:
            logger.info(f"[Beat {beat_number}] No new perceptions, decision: DO NOTHING")

    def _should_update_simple_memory(self, beat_number: int) -> bool:
        """Check if Simple Memory should be updated (every 16 beats)."""
        return beat_number > 0 and beat_number % 16 == 0

    def _should_update_complex_memory(self, beat_number: int) -> bool:
        """Check if Complex Memory should be updated (every 256 beats)."""
        return beat_number > 0 and beat_number % 256 == 0

    async def _generate_and_send_response(self) -> None:
        """Generate a response using LLM and send it back."""
        import logging
        logger = logging.getLogger(__name__)

        beat_number = self.current_beat_context.beat_number

        # Get context for LLM
        logger.info(f"[Beat {beat_number}] Preparing context for LLM...")
        context = self.get_context_for_llm()

        # Extract new messages from perceptions
        new_messages = []
        for p in self.current_beat_context.new_perceptions:
            if p.type == 'message' and p.source.startswith('user:'):
                content = p.content
                if isinstance(content, dict):
                    content = content.get('content', str(content))
                new_messages.append(f"User says: {content}")

        if not new_messages:
            logger.info(f"[Beat {beat_number}] No user messages to respond to")
            return

        logger.info(f"[Beat {beat_number}] Calling LLM for response generation...")

        # Prepare request data for logging
        request_data = {
            'being_id': self.being.id,
            'identity': self.identity.get_identity_context(),
            'memory_context': context,
            'new_messages': new_messages,
            'timestamp': datetime.utcnow().isoformat()
        }

        # Save LLM request
        from .perception import PerceptionHistory
        history = PerceptionHistory(self.being.storage_path)
        history.save_llm_request(beat_number, request_data)

        # Generate response
        try:
            response = await self.llm_client.generate_response(
                being_id=self.being.id,
                identity=self.identity.get_identity_context(),
                memory_context=context,
                new_messages=new_messages
            )

            # Save LLM response
            response_data = {
                'response': response,
                'timestamp': datetime.utcnow().isoformat()
            }
            history.save_llm_response(beat_number, response_data)

            if response.get('type') == 'message' and response.get('content'):
                content = response['content']
                logger.info(f"[Beat {beat_number}] LLM generated response: {content[:100]}...")
                # Send the response back to the user
                await self._send_message(content)
            else:
                logger.info(f"[Beat {beat_number}] LLM returned empty or non-message response, decision: DO NOTHING")

        except Exception as e:
            logger.error(f"[Beat {beat_number}] Error generating response: {e}")
            # Save error as response
            error_data = {
                'error': str(e),
                'timestamp': datetime.utcnow().isoformat()
            }
            history.save_llm_response(beat_number, error_data)
            # Don't send error to user, just log it

    async def _send_message(self, content: str) -> None:
        """Send a message from the Being to the user."""
        from being.perception import PerceptionHistory
        from being.models import PerceptionEntry
        import uuid
        import logging
        logger = logging.getLogger(__name__)

        beat_number = self.current_beat_context.beat_number if self.current_beat_context else self.being.state.current_beat

        logger.info(f"[Beat {beat_number}] Executing response: SEND MESSAGE")
        logger.info(f"[Beat {beat_number}] Message content: {content[:100]}...")

        # Create perception entry for Being's own message
        entry = PerceptionEntry(
            beat=beat_number,
            timestamp=datetime.utcnow(),
            type='message',
            source=f"being:{self.being.id}",
            content={
                'id': str(uuid.uuid4()),
                'type': 'direct',
                'content': content
            },
            context={'outgoing': True}
        )

        # Write to Being's perception history
        logger.info(f"[Beat {beat_number}] Writing message to perception history...")
        history = PerceptionHistory(self.being.storage_path)
        history.append(entry)
        logger.info(f"[Beat {beat_number}] Message written to perception history")
        logger.info(f"[Beat {beat_number}] Response execution completed")

    def _format_perception(self, entry: PerceptionEntry) -> str:
        """Format a perception entry for memory storage."""
        if entry.type == 'message':
            return f"Message from {entry.source}: {entry.content}"
        elif entry.type == 'tool_result':
            return f"Tool {entry.source} result: {entry.content}"
        else:
            return f"{entry.type}: {entry.content}"

    async def freeze(self) -> None:
        """
        Freeze the Being:
        1. Save memory layers
        2. Save state
        3. Release resources
        """
        import logging
        logger = logging.getLogger(__name__)

        beat_number = self.current_beat_context.beat_number if self.current_beat_context else 0
        logger.info(f"[Beat {beat_number}] === PHASE 3: FREEZE ===")

        self.being.state.status = BeingStatus.FREEZING
        logger.info(f"[Beat {beat_number}] Status changed to FREEZING")

        # Save memory layers
        logger.info(f"[Beat {beat_number}] Saving memory layers...")
        self.simple_memory.save()
        logger.info(f"[Beat {beat_number}] Simple Memory saved")
        self.complex_memory.save()
        logger.info(f"[Beat {beat_number}] Complex Memory saved")
        self.eternal_memory.save()
        logger.info(f"[Beat {beat_number}] Eternal Memory saved")

        # Update state
        self.being.state.status = BeingStatus.FROZEN
        self.being.state.current_beat = beat_number
        logger.info(f"[Beat {beat_number}] Status changed to FROZEN")

        # Save to storage (handled by StateManager)
        logger.info(f"[Beat {beat_number}] State saved to storage")

        # Clear context
        self.current_beat_context = None
        logger.info(f"[Beat {beat_number}] Context cleared, resources released")

    def get_context_for_llm(self, raw_cache_size: int = 10) -> dict:
        """
        Prepare context for LLM processing.
        Includes:
        - Identity (Eternal Memory - slow decay view)
        - Complex Memory (medium decay view)
        - Simple Memory (fast decay view)
        - Raw cache (recent perceptions)
        """
        # Get recent perceptions for raw cache
        raw_cache = []
        if self.current_beat_context:
            raw_cache = [
                {
                    'beat': p.beat,
                    'type': p.type,
                    'source': p.source,
                    'content': p.content
                }
                for p in self.current_beat_context.new_perceptions[-raw_cache_size:]
            ]

        return {
            'identity': self.identity.get_identity_context(),
            'eternal_memory': self.eternal_memory.get_root_content(),
            'complex_memory': self.complex_memory.get_root_content(),
            'simple_memory': self.simple_memory.get_root_content(),
            'raw_cache': raw_cache,
            'current_beat': self.being.state.current_beat,
            'active_conversations': self.being.state.active_conversations,
            'current_goals': self.being.state.current_goals
        }
