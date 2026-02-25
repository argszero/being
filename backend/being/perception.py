"""Perception system for Being - Perception History management."""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import PerceptionEntry, Message, ToolResult


class PerceptionHistory:
    """
    Manages the Perception History for a Being using per-beat folder structure.

    Storage structure:
        perception_history/
        ├── beat_0001/
        │   ├── perceptions.jsonl   <- Perceptions for beat 1 (JSON Lines)
        │   ├── processed           <- Empty file, exists if processed
        │   ├── llm_req.json        <- LLM request data (optional)
        │   └── llm_res.json        <- LLM response data (optional)
        ├── beat_0002/
        │   ├── perceptions.jsonl
        │   ├── processed
        │   ├── llm_req.json
        │   └── llm_res.json
        └── ...

    - Each beat has its own folder
    - 'perceptions.jsonl' contains all perceptions for that beat (JSON Lines)
    - 'processed' is an empty file that exists if the beat has been processed
    - 'llm_req.json' stores the LLM request data for debugging/auditing
    - 'llm_res.json' stores the LLM response data for debugging/auditing
    """

    def __init__(self, storage_path: Path):
        self.storage_path = storage_path
        self.perception_history_path = storage_path / 'perception_history'

    def _get_beat_folder(self, beat: int) -> Path:
        """Get the folder path for a specific beat."""
        return self.perception_history_path / f'beat_{beat:04d}'

    def _get_perceptions_file(self, beat: int) -> Path:
        """Get the perceptions.jsonl file path for a specific beat."""
        return self._get_beat_folder(beat) / 'perceptions.jsonl'

    def _get_processed_marker(self, beat: int) -> Path:
        """Get the processed marker file path for a specific beat."""
        return self._get_beat_folder(beat) / 'processed'

    def append(self, entry: PerceptionEntry) -> None:
        """Append a perception entry to the history.

        Writes to the appropriate beat folder and removes the processed marker
        to indicate this beat needs reprocessing.
        """
        beat_folder = self._get_beat_folder(entry.beat)
        beat_folder.mkdir(parents=True, exist_ok=True)

        perceptions_file = beat_folder / 'perceptions.jsonl'

        # Append perception to the file
        with open(perceptions_file, 'a') as f:
            f.write(entry.to_json_line() + '\n')

        # Remove processed marker to indicate this beat needs reprocessing
        processed_marker = beat_folder / 'processed'
        if processed_marker.exists():
            processed_marker.unlink()

    def append_message(self, beat: int, message: Message) -> None:
        """Append a message perception."""
        entry = PerceptionEntry(
            id=message.id,
            beat=beat,
            timestamp=message.timestamp,
            type='message',
            source=message.source,
            content={
                'type': message.type,
                'content': message.content
            },
            context=message.context
        )
        self.append(entry)

    def append_tool_result(self, beat: int, result: ToolResult) -> None:
        """Append a tool result perception."""
        entry = PerceptionEntry(
            id=str(uuid.uuid4()),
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
            id=str(uuid.uuid4()),
            beat=beat,
            timestamp=datetime.utcnow(),
            type='system',
            source='system',
            content=notification,
            context=context or {}
        )
        self.append(entry)

    def read_beat(self, beat: int) -> list[PerceptionEntry]:
        """Read all perceptions for a specific beat."""
        entries = []

        perceptions_file = self._get_perceptions_file(beat)
        if not perceptions_file.exists():
            return entries

        with open(perceptions_file, 'r') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                    entry = PerceptionEntry.from_dict(data)
                    entries.append(entry)
                except json.JSONDecodeError:
                    continue

        return entries

    def read_unprocessed_beats(self) -> dict[int, list[PerceptionEntry]]:
        """Read all unprocessed beats.

        Returns a dict mapping beat numbers to their perceptions.
        Unprocessed beats are those without a 'processed' marker file.
        """
        import logging
        logger = logging.getLogger(__name__)

        result = {}

        if not self.perception_history_path.exists():
            return result

        # Scan all beat folders
        for beat_folder in self.perception_history_path.iterdir():
            if not beat_folder.is_dir():
                continue

            # Parse beat number from folder name (beat_{n:04d})
            try:
                beat = int(beat_folder.name.split('_')[1])
            except (IndexError, ValueError):
                continue

            # Check if this beat has been processed
            processed_marker = beat_folder / 'processed'
            if processed_marker.exists():
                continue  # Skip processed beats

            # Read perceptions for this beat
            perceptions = self.read_beat(beat)
            if perceptions:
                result[beat] = perceptions
                logger.info(f"[PerceptionHistory] Found unprocessed beat {beat} with {len(perceptions)} perceptions")

        return result

    def mark_beat_processed(self, beat: int) -> None:
        """Mark a beat as processed by creating the processed marker file."""
        beat_folder = self._get_beat_folder(beat)
        if not beat_folder.exists():
            return

        processed_marker = beat_folder / 'processed'
        processed_marker.touch()

    def save_llm_request(self, beat: int, request_data: dict) -> None:
        """Save LLM request data for a beat."""
        beat_folder = self._get_beat_folder(beat)
        if not beat_folder.exists():
            return

        req_file = beat_folder / 'llm_req.json'
        with open(req_file, 'w') as f:
            json.dump(request_data, f, indent=2, ensure_ascii=False)

    def save_llm_response(self, beat: int, response_data: dict) -> None:
        """Save LLM response data for a beat."""
        beat_folder = self._get_beat_folder(beat)
        if not beat_folder.exists():
            return

        res_file = beat_folder / 'llm_res.json'
        with open(res_file, 'w') as f:
            json.dump(response_data, f, indent=2, ensure_ascii=False)

    def save_simple_memory_llm_request(self, beat: int, request_data: dict) -> None:
        """Save Simple Memory compression LLM request data for a beat."""
        beat_folder = self._get_beat_folder(beat)
        if not beat_folder.exists():
            return

        req_file = beat_folder / 'simple_memory_llm_req.json'
        with open(req_file, 'w') as f:
            json.dump(request_data, f, indent=2, ensure_ascii=False)

    def save_simple_memory_llm_response(self, beat: int, response_data: dict) -> None:
        """Save Simple Memory compression LLM response data for a beat."""
        beat_folder = self._get_beat_folder(beat)
        if not beat_folder.exists():
            return

        res_file = beat_folder / 'simple_memory_llm_res.json'
        with open(res_file, 'w') as f:
            json.dump(response_data, f, indent=2, ensure_ascii=False)

    def read_since(self, beat: int, last_timestamp: str = None) -> list[PerceptionEntry]:
        """Read all perceptions since a given beat.

        This method reads all unprocessed beats and filters by beat number.
        """
        import logging
        logger = logging.getLogger(__name__)

        entries = []
        unprocessed = self.read_unprocessed_beats()

        for b, perceptions in unprocessed.items():
            if b >= beat:
                entries.extend(perceptions)

        if entries:
            logger.info(f"[PerceptionHistory] read_since(beat={beat}): found {len(entries)} perceptions in {len(unprocessed)} unprocessed beats")

        return entries

    def read_range(self, start_beat: int, end_beat: int) -> list[PerceptionEntry]:
        """Read perceptions in a beat range."""
        entries = []

        for beat in range(start_beat, end_beat + 1):
            entries.extend(self.read_beat(beat))

        return entries

    def get_last_n(self, n: int) -> list[PerceptionEntry]:
        """Get the last N perception entries across all beats."""
        entries = []

        if not self.perception_history_path.exists():
            return entries

        # Get all beat numbers and sort
        beat_numbers = []
        for beat_folder in self.perception_history_path.iterdir():
            if not beat_folder.is_dir():
                continue
            try:
                beat = int(beat_folder.name.split('_')[1])
                beat_numbers.append(beat)
            except (IndexError, ValueError):
                continue

        beat_numbers.sort(reverse=True)

        # Read from most recent beats until we have N entries
        for beat in beat_numbers:
            beat_entries = self.read_beat(beat)
            entries.extend(beat_entries)
            if len(entries) >= n:
                break

        return entries[-n:] if len(entries) > n else entries

    def get_total_count(self) -> int:
        """Get total number of perception entries across all beats."""
        count = 0

        if not self.perception_history_path.exists():
            return count

        for beat_folder in self.perception_history_path.iterdir():
            if not beat_folder.is_dir():
                continue

            perceptions_file = beat_folder / 'perceptions.jsonl'
            if not perceptions_file.exists():
                continue

            with open(perceptions_file, 'r') as f:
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
