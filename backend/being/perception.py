"""Perception system for Being - Perception History management."""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import PerceptionEntry, Message, ToolResult


class PerceptionHistory:
    """
    Manages the Perception History for a Being.
    - Append-only log of all perceptions
    - JSON Lines format for easy parsing
    - Source of truth for memory compression
    """

    def __init__(self, storage_path: Path):
        self.storage_path = storage_path
        self.file_path = storage_path / 'perception_history.jsonl'

    def append(self, entry: PerceptionEntry) -> None:
        """Append a perception entry to the history."""
        self.storage_path.mkdir(parents=True, exist_ok=True)

        with open(self.file_path, 'a') as f:
            f.write(entry.to_json_line() + '\n')

    def append_message(self, beat: int, message: Message) -> None:
        """Append a message perception."""
        entry = PerceptionEntry(
            beat=beat,
            timestamp=message.timestamp,
            type='message',
            source=message.source,
            content={
                'id': message.id,
                'type': message.type,
                'content': message.content
            },
            context=message.context
        )
        self.append(entry)

    def append_tool_result(self, beat: int, result: ToolResult) -> None:
        """Append a tool result perception."""
        entry = PerceptionEntry(
            beat=beat,
            timestamp=result.timestamp,
            type='tool_result',
            source=result.tool_name,
            content={
                'tool_call_id': result.tool_call_id,
                'result': result.result,
                'success': result.success,
                'error_message': result.error_message,
                'execution_time_ms': result.execution_time_ms
            },
            context={'tool_call_id': result.tool_call_id}
        )
        self.append(entry)

    def append_system_notification(self, beat: int, notification: str, context: dict = None) -> None:
        """Append a system notification."""
        entry = PerceptionEntry(
            beat=beat,
            timestamp=datetime.utcnow(),
            type='system',
            source='system',
            content=notification,
            context=context or {}
        )
        self.append(entry)

    def read_since(self, beat: int, last_timestamp: str = None) -> list[PerceptionEntry]:
        """Read all perceptions since a given beat and optional timestamp.

        Uses (beat, timestamp) composite to handle multiple perceptions at same beat.
        """
        import logging
        logger = logging.getLogger(__name__)

        entries = []

        if not self.file_path.exists():
            logger.warning(f"[PerceptionHistory] File not found: {self.file_path}")
            return entries

        total_lines = 0
        matched_lines = 0

        with open(self.file_path, 'r') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue

                total_lines += 1

                try:
                    data = json.loads(line)
                    entry = PerceptionEntry.from_dict(data)
                    entry_ts = entry.timestamp.isoformat() if entry.timestamp else ""

                    # Use composite key: beat > query_beat OR (beat == query_beat AND timestamp > query_timestamp)
                    if entry.beat > beat:
                        entries.append(entry)
                        matched_lines += 1
                    elif entry.beat == beat and last_timestamp:
                        if entry_ts > last_timestamp:
                            entries.append(entry)
                            matched_lines += 1
                except (json.JSONDecodeError, KeyError):
                    continue

        if total_lines > 0:
            logger.info(f"[PerceptionHistory] read_since(beat={beat}, last_timestamp={last_timestamp}): total_lines={total_lines}, matched={matched_lines}")

        return entries

    def read_range(self, start_beat: int, end_beat: int) -> list[PerceptionEntry]:
        """Read perceptions in a beat range."""
        entries = []

        if not self.file_path.exists():
            return entries

        with open(self.file_path, 'r') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                    entry = PerceptionEntry.from_dict(data)
                    if start_beat <= entry.beat <= end_beat:
                        entries.append(entry)
                except (json.JSONDecodeError, KeyError):
                    continue

        return entries

    def get_last_n(self, n: int) -> list[PerceptionEntry]:
        """Get the last N perception entries."""
        entries = []

        if not self.file_path.exists():
            return entries

        # Read all entries and get last N
        with open(self.file_path, 'r') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                    entry = PerceptionEntry.from_dict(data)
                    entries.append(entry)
                except (json.JSONDecodeError, KeyError):
                    continue

        return entries[-n:] if n < len(entries) else entries

    def get_total_count(self) -> int:
        """Get total number of perception entries."""
        if not self.file_path.exists():
            return 0

        count = 0
        with open(self.file_path, 'r') as f:
            for line in f:
                if line.strip():
                    count += 1

        return count


class MessageDistributor:
    """
    Distributes messages between Beings.
    - Writes messages to sender's perception_history ("I sent...")
    - Writes messages to all recipients' perception_history ("X sent...")
    """

    def __init__(self, storage_base: Path, current_beat: int = 0):
        self.storage_base = storage_base
        self.current_beat = current_beat

    def send_direct_message(self, sender_id: str, recipient_id: str, universe_id: str,
                           content: str, context: dict = None) -> Message:
        """Send a direct message from one Being to another."""
        message = Message(
            id=str(uuid.uuid4()),
            beat=self.current_beat,
            timestamp=datetime.utcnow(),
            type='direct',
            source=f"being:{sender_id}",
            content=content,
            context=context or {}
        )

        # Write to sender's history
        sender_history = self._get_history(sender_id, universe_id)
        sender_history.append_message(self.current_beat, message)

        # Write to recipient's history
        recipient_history = self._get_history(recipient_id, universe_id)
        message.source = f"being:{sender_id}"
        recipient_history.append_message(self.current_beat, message)

        return message

    def send_group_message(self, sender_id: str, group_id: str, universe_id: str,
                          content: str, recipient_ids: list[str],
                          context: dict = None) -> Message:
        """Send a message to a group."""
        message = Message(
            id=str(uuid.uuid4()),
            beat=self.current_beat,
            timestamp=datetime.utcnow(),
            type='group',
            source=f"being:{sender_id}",
            content=content,
            context={**(context or {}), 'group_id': group_id}
        )

        # Write to sender's history
        sender_history = self._get_history(sender_id, universe_id)
        sender_history.append_message(self.current_beat, message)

        # Write to all recipients' history
        for recipient_id in recipient_ids:
            if recipient_id != sender_id:
                recipient_history = self._get_history(recipient_id, universe_id)
                recipient_history.append_message(self.current_beat, message)

        return message

    def send_user_message(self, user_id: str, being_id: str, universe_id: str,
                         content: str, context: dict = None) -> Message:
        """Send a message from a user to a Being."""
        message = Message(
            id=str(uuid.uuid4()),
            beat=self.current_beat,
            timestamp=datetime.utcnow(),
            type='direct',
            source=f"user:{user_id}",
            content=content,
            context=context or {}
        )

        # Write to Being's history only
        being_history = self._get_history(being_id, universe_id)
        being_history.append_message(self.current_beat, message)

        return message

    def send_being_response(self, being_id: str, user_id: str, universe_id: str,
                           content: str, context: dict = None) -> Message:
        """Send a response from a Being to a user."""
        message = Message(
            id=str(uuid.uuid4()),
            beat=self.current_beat,
            timestamp=datetime.utcnow(),
            type='direct',
            source=f"being:{being_id}",
            content=content,
            context={**(context or {}), 'to_user': user_id}
        )

        # Write to Being's history
        being_history = self._get_history(being_id, universe_id)
        being_history.append_message(self.current_beat, message)

        return message

    def _get_history(self, being_id: str, universe_id: str) -> PerceptionHistory:
        """Get the perception history for a Being."""
        storage_path = self.storage_base / 'universes' / universe_id / 'beings' / being_id
        return PerceptionHistory(storage_path)
