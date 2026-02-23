"""Compression engine with different decay rules for memory layers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from being.memory.tree_utils import HexTreeNode


class DecayRule(ABC):
    """Abstract base class for memory decay rules."""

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

    def get_prompt_template(self) -> str:
        return """Merge the following 16 historical segments into a single fast-decay summary.

RULES:
- Most recent 4 segments: Keep relatively clear summary
- Middle 8 segments: Simplify significantly, keep only key patterns
- Oldest 4 segments: Extremely vague, keep only "something happened" impression
- Focus on recent context, let older details fade quickly
- Output in first person ("I remember...", "I experienced...")

Historical Segments 1-16 (oldest to newest):
{segments}

Fast-Decay Summary (max 300 tokens, recent emphasis):
"""

    def get_max_tokens(self) -> int:
        return 300


class MediumDecayRule(DecayRule):
    """
    Medium decay rule for Complex Memory.
    - Important experiences: Long-term retention
    - Regular details: Gradual fading
    - Key patterns and relationships preserved
    """

    def get_prompt_template(self) -> str:
        return """Merge the following 16 historical segments into a single medium-decay summary.

RULES:
- Extract important patterns and key experiences
- Preserve significant relationships and projects
- Regular details can fade, but essence remains
- Recent 4 segments: More detail
- Middle 8 segments: Moderate simplification
- Oldest 4 segments: Key patterns only
- Output in first person ("I learned...", "I worked on...")

Historical Segments 1-16 (oldest to newest):
{segments}

Medium-Decay Summary (max 500 tokens, pattern emphasis):
"""

    def get_max_tokens(self) -> int:
        return 500


class SlowDecayRule(DecayRule):
    """
    Slow decay rule for Eternal Memory (Core).
    - Core identity: Almost no decay
    - Values and long-term goals: Permanent preservation
    - Fundamental traits preserved
    """

    def get_prompt_template(self) -> str:
        return """Merge the following 16 historical segments into a single slow-decay summary for CORE IDENTITY.

RULES:
- Extract CORE IDENTITY elements only
- Values, fundamental traits: ALMOST NO DECAY
- Long-term goals: PERMANENT PRESERVATION
- What defines WHO I AM should be preserved clearly
- Recent 4 segments: Include identity-relevant details
- Middle 8 segments: Identity essence preserved
- Oldest 4 segments: Core identity features almost undecayed
- Output in first person ("I am...", "My core values are...")

Historical Segments 1-16 (oldest to newest):
{segments}

Slow-Decay Summary - CORE IDENTITY (max 400 tokens, identity preservation):
"""

    def get_max_tokens(self) -> int:
        return 400


@dataclass
class CompressionEngine:
    """Engine for compressing memory nodes using decay rules."""

    decay_rule: DecayRule

    def compress_nodes(self, nodes: list["HexTreeNode"]) -> str:
        """
        Compress multiple nodes into a single summary.
        This is a placeholder - in real implementation, this would call LLM.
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
        response = await llm_client.complete(
            prompt=prompt,
            max_tokens=self.decay_rule.get_max_tokens(),
            temperature=0.3
        )

        return response.strip()
