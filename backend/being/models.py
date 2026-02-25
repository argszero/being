"""Core Being data models."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Any, Optional
import json
import orjson


class BeingStatus(Enum):
    """Status of a Being in its lifecycle."""
    FROZEN = auto()
    ACTIVATING = auto()
    ACTIVE = auto()
    FREEZING = auto()
    ERROR = auto()


@dataclass
class Message:
    """A message in the Being system."""
    id: str
    beat: int
    timestamp: datetime
    type: str  # 'direct', 'group', 'system'
    source: str  # Format: 'user:name' or 'being:name'
    content: str
    context: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'Message':
        return cls(
            id=data.get('id', ''),
            beat=data.get('beat', 0),
            timestamp=datetime.fromisoformat(data.get('timestamp', datetime.utcnow().isoformat())),
            type=data.get('type', 'direct'),
            source=data.get('source', ''),
            content=data.get('content', ''),
            context=data.get('context', {})
        )

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'beat': self.beat,
            'timestamp': self.timestamp.isoformat(),
            'type': self.type,
            'source': self.source,
            'content': self.content,
            'context': self.context
        }


@dataclass
class ToolResult:
    """Result from a tool execution."""
    tool_call_id: str
    beat: int
    timestamp: datetime
    tool_name: str
    result: Any
    success: bool
    error_message: Optional[str] = None
    execution_time_ms: int = 0

    @classmethod
    def from_dict(cls, data: dict) -> 'ToolResult':
        return cls(
            tool_call_id=data.get('tool_call_id', ''),
            beat=data.get('beat', 0),
            timestamp=datetime.fromisoformat(data.get('timestamp', datetime.utcnow().isoformat())),
            tool_name=data.get('tool_name', ''),
            result=data.get('result'),
            success=data.get('success', True),
            error_message=data.get('error_message'),
            execution_time_ms=data.get('execution_time_ms', 0)
        )

    def to_dict(self) -> dict:
        return {
            'tool_call_id': self.tool_call_id,
            'beat': self.beat,
            'timestamp': self.timestamp.isoformat(),
            'tool_name': self.tool_name,
            'result': self.result,
            'success': self.success,
            'error_message': self.error_message,
            'execution_time_ms': self.execution_time_ms
        }


@dataclass
class PerceptionEntry:
    """A single entry in the Perception History."""
    id: str  # Unique identifier for this perception
    beat: int
    timestamp: datetime
    type: str  # 'message', 'tool_result', 'system'
    source: str
    content: Any
    context: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'PerceptionEntry':
        return cls(
            id=data.get('id', ''),
            beat=data.get('beat', 0),
            timestamp=datetime.fromisoformat(data.get('timestamp', datetime.utcnow().isoformat())),
            type=data.get('type', 'message'),
            source=data.get('source', ''),
            content=data.get('content', ''),
            context=data.get('context', {})
        )

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'beat': self.beat,
            'timestamp': self.timestamp.isoformat(),
            'type': self.type,
            'source': self.source,
            'content': self.content,
            'context': self.context
        }

    def to_json_line(self) -> str:
        """Convert to JSON Lines format."""
        return json.dumps(self.to_dict(), ensure_ascii=False)


@dataclass
class BeatContext:
    """Context for a single Beat execution."""
    beat_number: int
    new_perceptions: list[PerceptionEntry] = field(default_factory=list)
    memory_context: dict = field(default_factory=dict)

    def has_new_perceptions(self) -> bool:
        return len(self.new_perceptions) > 0


@dataclass
class BeingState:
    """Serializable state of a Being."""
    being_id: str
    universe_id: str
    status: BeingStatus
    current_beat: int
    last_processed_beat: int
    created_at: datetime
    updated_at: datetime

    # Memory layer references (stored separately, these are paths/IDs)
    simple_memory_root: Optional[str] = None
    complex_memory_root: Optional[str] = None
    eternal_memory_root: Optional[str] = None

    # Active state (transient)
    active_conversations: list[str] = field(default_factory=list)
    current_goals: list[str] = field(default_factory=list)

    # Identity configuration
    primary_language: str = "zh"  # Primary language: "zh" for Chinese, "en" for English

    def to_dict(self) -> dict:
        return {
            'being_id': self.being_id,
            'universe_id': self.universe_id,
            'status': self.status.name,
            'current_beat': self.current_beat,
            'last_processed_beat': self.last_processed_beat,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'simple_memory_root': self.simple_memory_root,
            'complex_memory_root': self.complex_memory_root,
            'eternal_memory_root': self.eternal_memory_root,
            'active_conversations': self.active_conversations,
            'current_goals': self.current_goals,
            'primary_language': self.primary_language
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'BeingState':
        return cls(
            being_id=data.get('being_id', ''),
            universe_id=data.get('universe_id', ''),
            status=BeingStatus[data.get('status', 'FROZEN')],
            current_beat=data.get('current_beat', 0),
            last_processed_beat=data.get('last_processed_beat', 0),
            created_at=datetime.fromisoformat(data.get('created_at', datetime.utcnow().isoformat())),
            updated_at=datetime.fromisoformat(data.get('updated_at', datetime.utcnow().isoformat())),
            simple_memory_root=data.get('simple_memory_root'),
            complex_memory_root=data.get('complex_memory_root'),
            eternal_memory_root=data.get('eternal_memory_root'),
            active_conversations=data.get('active_conversations', []),
            current_goals=data.get('current_goals', []),
            primary_language=data.get('primary_language', 'zh')
        )


@dataclass
class Being:
    """Core Being entity."""
    id: str
    universe_id: str
    config_path: Path
    state: BeingState
    storage_path: Path

    @classmethod
    def create_new(cls, being_id: str, universe_id: str, config_path: Path, storage_base: Path) -> 'Being':
        """Create a new Being with initial state."""
        now = datetime.utcnow()
        storage_path = storage_base / 'universes' / universe_id / 'beings' / being_id

        state = BeingState(
            being_id=being_id,
            universe_id=universe_id,
            status=BeingStatus.FROZEN,
            current_beat=0,
            last_processed_beat=0,
            created_at=now,
            updated_at=now
        )

        return cls(
            id=being_id,
            universe_id=universe_id,
            config_path=config_path,
            state=state,
            storage_path=storage_path
        )

    def get_perception_history_path(self) -> Path:
        """Get the path to the perception history directory."""
        return self.storage_path / 'perception_history'

    def get_perception_history_beat_path(self, beat: int) -> Path:
        """Get the path to a specific beat's perception history folder."""
        return self.storage_path / 'perception_history' / f'beat_{beat:04d}'

    def get_memory_path(self, layer: str) -> Path:
        """Get the path to a memory layer storage."""
        return self.storage_path / 'memory' / layer

    def get_being_json_path(self) -> Path:
        """Get the path to the being.json state file."""
        return self.storage_path / 'being.json'
