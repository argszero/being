"""Identity Core with Three-Layer Memory Integration."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class IdentityCore:
    """Core identity derived from Eternal Memory (slow-decay view)."""

    being_id: str
    core_personality: str = ""
    ethical_boundaries: str = ""
    primary_goals: list[str] = field(default_factory=list)
    communication_style: str = ""

    # Memory roots for time navigation
    eternal_memory_summary: str = ""  # Slow-decay view of complete history
    complex_memory_summary: str = ""  # Medium-decay view of complete history
    simple_memory_summary: str = ""   # Fast-decay view of complete history

    def get_identity_context(self) -> str:
        """Get the identity context for LLM prompts."""
        parts = [
            f"I am {self.being_id}.",
            f"My core personality: {self.core_personality}",
            f"My primary goals: {', '.join(self.primary_goals)}",
            f"My communication style: {self.communication_style}",
        ]

        if self.eternal_memory_summary:
            parts.append(f"My core identity (from complete history, slow-decay view): {self.eternal_memory_summary}")

        return "\n".join(parts)

    def update_from_eternal_memory(self, eternal_summary: str) -> None:
        """Update identity from Eternal Memory (slow-decay view)."""
        self.eternal_memory_summary = eternal_summary

    def update_from_complex_memory(self, complex_summary: str) -> None:
        """Update identity from Complex Memory (medium-decay view)."""
        self.complex_memory_summary = complex_summary

    def update_from_simple_memory(self, simple_summary: str) -> None:
        """Update identity from Simple Memory (fast-decay view)."""
        self.simple_memory_summary = simple_summary

    def get_memory_context(self) -> str:
        """Get all three memory layers as context."""
        parts = []

        if self.eternal_memory_summary:
            parts.append(f"[Eternal Memory - Core Identity]: {self.eternal_memory_summary}")

        if self.complex_memory_summary:
            parts.append(f"[Complex Memory - Important Patterns]: {self.complex_memory_summary}")

        if self.simple_memory_summary:
            parts.append(f"[Simple Memory - Recent Context]: {self.simple_memory_summary}")

        return "\n\n".join(parts) if parts else "No memory available yet."
