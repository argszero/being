"""Compression engine with different decay rules for memory layers."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional

if TYPE_CHECKING:
    from being.memory.tree_utils import HexTreeNode


class DecayRule(ABC):
    """Abstract base class for memory decay rules."""

    def __init__(self, primary_language: str = "zh"):
        """
        Initialize decay rule with primary language.

        Args:
            primary_language: Primary language for compression output (e.g., "zh", "en")
        """
        self.primary_language = primary_language

    @abstractmethod
    def get_prompt_template(self) -> str:
        """Get the prompt template for this decay rule."""
        pass

    @abstractmethod
    def get_max_tokens(self) -> int:
        """Get the maximum tokens for compressed output."""
        pass


class FastDecayRule(DecayRule):
    """
    Fast decay rule for Simple Memory.
    - Recent: Clear summary
    - Middle: Simplified, key patterns only
    - Old: Very vague, just impression
    """

    def __init__(self, primary_language: str = "zh"):
        super().__init__(primary_language)

    def get_prompt_template(self) -> str:
        lang_instruction = "zh" if self.primary_language == "zh" else "en"
        return f"""Merge the following 16 historical segments into a single fast-decay summary.

RULES:
- Content-based compression: Compress more when there's lots of content, less when sparse
- Important events (messages, interactions): ALWAYS preserve, compress less
- Unimportant events (No perception, empty): Compress more or summarize briefly
- Recent events: Keep more detail
- Older events: Gradually fade, but significant events leave traces
- If content is sparse (mostly empty), even old meaningful events should be mentioned
- If content is dense, focus on important patterns and recent details
- Output in first person ("I remember...", "I experienced...")
- IMPORTANT: Output must be in {'Chinese (中文)' if lang_instruction == "zh" else 'English'}

Historical Segments 1-16 (oldest to newest):
{{segments}}

Fast-Decay Summary (max 3000 characters, content-aware compression):
"""

    def get_max_tokens(self) -> int:
        # Return None to not limit max_tokens
        # The character limit is enforced in the prompt template
        return None


class MediumDecayRule(DecayRule):
    """
    Medium decay rule for Complex Memory.
    - Important experiences: Long-term retention
    - Regular details: Gradual fading
    - Key patterns and relationships preserved
    """

    def __init__(self, primary_language: str = "zh"):
        super().__init__(primary_language)

    def get_prompt_template(self) -> str:
        lang_instruction = "zh" if self.primary_language == "zh" else "en"
        return f"""Merge the following 16 historical segments into a single medium-decay summary.

RULES:
- Extract important patterns and key experiences
- Preserve significant relationships and projects
- Regular details can fade, but essence remains
- Recent 4 segments: More detail
- Middle 8 segments: Moderate simplification
- Oldest 4 segments: Key patterns only
- Output in first person ("I learned...", "I worked on...")
- IMPORTANT: Output must be in {'Chinese (中文)' if lang_instruction == "zh" else 'English'}

Historical Segments 1-16 (oldest to newest):
{{segments}}

Medium-Decay Summary (max 5000 characters, pattern emphasis):
"""

    def get_max_tokens(self) -> int:
        # Return None to not limit max_tokens
        # The character limit is enforced in the prompt template
        return None


class SlowDecayRule(DecayRule):
    """
    Slow decay rule for Eternal Memory (Core).
    - Core identity: Almost no decay
    - Values and long-term goals: Permanent preservation
    - Fundamental traits preserved
    """

    def __init__(self, primary_language: str = "zh"):
        super().__init__(primary_language)

    def get_prompt_template(self) -> str:
        lang_instruction = "zh" if self.primary_language == "zh" else "en"
        return f"""Merge the following 16 historical segments into a single slow-decay summary for CORE IDENTITY.

RULES:
- Extract CORE IDENTITY elements only
- Values, fundamental traits: ALMOST NO DECAY
- Long-term goals: PERMANENT PRESERVATION
- What defines WHO I AM should be preserved clearly
- Recent 4 segments: Include identity-relevant details
- Middle 8 segments: Identity essence preserved
- Oldest 4 segments: Core identity features almost undecayed
- Output in first person ("I am...", "My core values are...")
- IMPORTANT: Output must be in {'Chinese (中文)' if lang_instruction == "zh" else 'English'}

Historical Segments 1-16 (oldest to newest):
{{segments}}

Slow-Decay Summary - CORE IDENTITY (max 1000 characters, identity preservation):
"""

    def get_max_tokens(self) -> int:
        # Return None to not limit max_tokens
        # The character limit is enforced in the prompt template
        return None


@dataclass
class CompressionResult:
    """Result of compression including content and LLM interaction data."""
    content: str
    prompt: str
    response: str
    model: str = ""
    timestamp: str = ""
    llm_request: Optional[dict] = None  # Original LLM request
    llm_response_raw: Optional[str] = None  # Original LLM response (raw)


@dataclass
class CompressionEngine:
    """Engine for compressing memory nodes using decay rules."""

    decay_rule: DecayRule
    llm_client: Optional[Any] = field(default=None, repr=False)
    log_callback: Optional[Callable[[str, dict], None]] = field(default=None, repr=False)
    model_name: str = "placeholder"

    def compress_nodes(self, nodes: list["HexTreeNode"]) -> str:
        """
        Compress multiple nodes into a single summary.
        If llm_client is set, uses LLM; otherwise uses placeholder.
        """
        # Format the segments for the prompt
        segments = []
        for i, node in enumerate(nodes, 1):
            segments.append(f"\n--- Segment {i} (Beats {node.range_start}-{node.range_end}) ---\n{node.content}")

        segments_text = "\n".join(segments)
        prompt = self.decay_rule.get_prompt_template().format(segments=segments_text)

        # TODO: In real implementation, call LLM here
        # For now, return a simple concatenation as placeholder
        return self._placeholder_compression(nodes)

    async def compress_nodes_async(self, nodes: list["HexTreeNode"]) -> CompressionResult:
        """
        Compress nodes asynchronously using LLM if available.
        Returns CompressionResult with content and LLM interaction data for logging.
        """
        # Format the segments for the prompt
        segments = []
        for i, node in enumerate(nodes, 1):
            segments.append(f"\n--- Segment {i} (Beats {node.range_start}-{node.range_end}) ---\n{node.content}")

        segments_text = "\n".join(segments)
        prompt = self.decay_rule.get_prompt_template().format(segments=segments_text)

        timestamp = datetime.utcnow().isoformat()

        llm_request = None
        llm_response_raw = None

        if self.llm_client:
            # Call LLM
            try:
                messages = [{"role": "user", "content": prompt}]
                max_tokens = self.decay_rule.get_max_tokens()
                llm_request = {
                    "model": getattr(self.llm_client, 'model', 'unknown'),
                    "messages": messages,
                    "temperature": 1.0
                }
                # Only add max_tokens if it's not None
                if max_tokens is not None:
                    llm_request["max_tokens"] = max_tokens
                import logging as _logging
                _logger = _logging.getLogger(__name__)
                _logger.info(f"[compress_nodes_async] Calling LLM with {len(messages)} messages")
                complete_kwargs = {
                    "messages": messages,
                    "temperature": 1.0
                }
                if max_tokens is not None:
                    complete_kwargs["max_tokens"] = max_tokens
                response = await self.llm_client.complete(**complete_kwargs)
                _logger.info(f"[compress_nodes_async] LLM returned: type={type(response)}")
                # Handle both old format (string) and new format (dict with content and raw_response)
                if isinstance(response, dict):
                    response_text = response.get("content", "").strip() if response.get("content") else ""
                    llm_response_raw = response.get("raw_response", response)
                    _logger.info(f"[compress_nodes_async] Extracted content: {repr(response_text)[:100] if response_text else '(empty)'}")
                else:
                    # Fallback for backward compatibility
                    response_text = response.strip() if response else ""
                    llm_response_raw = response
                    _logger.info(f"[compress_nodes_async] Response (legacy): {repr(response_text)[:100] if response_text else '(empty)'}")
            except Exception as e:
                response_text = f"[Error: {e}]"
                llm_response_raw = str(e)
        else:
            # Use placeholder
            response_text = self._placeholder_compression(nodes)

        # Log LLM interaction if callback is provided
        if self.log_callback:
            log_data = {
                'prompt': prompt,
                'response': response_text,
                'model': self.model_name,
                'timestamp': timestamp,
                'node_count': len(nodes),
                'decay_rule': self.decay_rule.__class__.__name__
            }
            self.log_callback('compression', log_data)

        return CompressionResult(
            content=response_text,
            prompt=prompt,
            response=response_text,
            model=self.model_name,
            timestamp=timestamp,
            llm_request=llm_request,
            llm_response_raw=llm_response_raw
        )

    def _placeholder_compression(self, nodes: list["HexTreeNode"]) -> str:
        """Placeholder compression that just summarizes what happened."""
        if not nodes:
            return ""

        # Simple heuristic: take first sentence of each, emphasizing recent
        parts = []
        n = len(nodes)

        for i, node in enumerate(nodes):
            # Weight recent nodes more
            weight = "[Recent]" if i >= n - 4 else "[Earlier]" if i >= n - 12 else "[Old]"
            content = node.content[:100] + "..." if len(node.content) > 100 else node.content
            parts.append(f"{weight} {content}")

        return " | ".join(parts)

    async def compress_with_llm(self, nodes: list["HexTreeNode"], llm_client) -> str:
        """
        Compress nodes using actual LLM.
        To be implemented when LLM client is available.
        """
        segments = []
        for i, node in enumerate(nodes, 1):
            segments.append(f"\n--- Segment {i} (Beats {node.range_start}-{node.range_end}) ---\n{node.content}")

        segments_text = "\n".join(segments)
        prompt = self.decay_rule.get_prompt_template().format(segments=segments_text)

        # Call LLM (implementation depends on LLM client)
        max_tokens = self.decay_rule.get_max_tokens()
        complete_kwargs = {
            "prompt": prompt,
            "temperature": 0.3
        }
        if max_tokens is not None:
            complete_kwargs["max_tokens"] = max_tokens
        response = await llm_client.complete(**complete_kwargs)

        return response.strip()
