"""State manager for Being lifecycle."""

import json
import shutil
from pathlib import Path
from typing import Optional

from being.models import Being, BeingState, BeingStatus
from config.being import BeingConfig
from config.loader import get_config_loader


class StateManager:
    """Manages Being state persistence and retrieval."""

    def __init__(self, storage_base: Path):
        self.storage_base = storage_base
        self.config_loader = get_config_loader()

    def create_being(self, being_id: str, universe_id: str, config_id: str = "assistant") -> Being:
        """Create a new Being in a Universe."""
        # Load Being configuration
        config = self.config_loader.get_being_config(config_id)
        if not config:
            raise ValueError(f"Being configuration not found: {config_id}")

        # Create Being
        being = Being.create_new(
            being_id=being_id,
            universe_id=universe_id,
            config_path=Path(f"config/beings/{config_id}.json"),
            storage_base=self.storage_base
        )

        # Set primary language from config
        if config and config.identity_configuration:
            being.state.primary_language = config.identity_configuration.primary_language or "zh"
        else:
            being.state.primary_language = "zh"

        # Create storage directories
        being.storage_path.mkdir(parents=True, exist_ok=True)
        (being.storage_path / 'memory').mkdir(exist_ok=True)

        # Save initial state
        self._save_being_state(being)

        # Copy config
        config_dest = being.storage_path / 'config.json'
        with open(config_dest, 'w') as f:
            json.dump({
                'being_id': being_id,
                'config_id': config_id,
                'display_name': config.display_name,
                'description': config.description
            }, f, indent=2)

        # Create perception history directory
        perception_history_dir = being.storage_path / 'perception_history'
        perception_history_dir.mkdir(exist_ok=True)

        return being

    def load_being(self, being_id: str, universe_id: str) -> Optional[Being]:
        """Load a Being from storage."""
        storage_path = self._get_being_storage_path(being_id, universe_id)

        if not storage_path.exists():
            return None

        state_file = storage_path / 'being.json'
        if not state_file.exists():
            return None

        # Load state
        with open(state_file, 'r') as f:
            state_data = json.load(f)

        state = BeingState.from_dict(state_data)

        # Load config path
        config_file = storage_path / 'config.json'
        config_path = None
        if config_file.exists():
            with open(config_file, 'r') as f:
                config_data = json.load(f)
                config_id = config_data.get('config_id', 'assistant')
                config_path = Path(f"config/beings/{config_id}.json")

        return Being(
            id=being_id,
            universe_id=universe_id,
            config_path=config_path or Path("config/beings/assistant.json"),
            state=state,
            storage_path=storage_path
        )

    def save_being_state(self, being: Being) -> None:
        """Save a Being's state."""
        self._save_being_state(being)

    def _save_being_state(self, being: Being) -> None:
        """Internal method to save Being state."""
        from datetime import datetime
        being.state.updated_at = datetime.utcnow()

        state_file = being.storage_path / 'being.json'
        # Write to temporary file first, then rename for atomic operation
        temp_file = being.storage_path / 'being.json.tmp'
        with open(temp_file, 'w') as f:
            json.dump(being.state.to_dict(), f, indent=2)
        temp_file.rename(state_file)

    def delete_being(self, being_id: str, universe_id: str) -> bool:
        """Delete a Being and all its data."""
        storage_path = self._get_being_storage_path(being_id, universe_id)

        if not storage_path.exists():
            return False

        shutil.rmtree(storage_path)
        return True

    def list_beings(self, universe_id: str) -> list[str]:
        """List all Being IDs in a Universe."""
        universe_path = self.storage_base / 'universes' / universe_id
        beings_path = universe_path / 'beings'

        if not beings_path.exists():
            return []

        being_ids = []
        for being_dir in beings_path.iterdir():
            if being_dir.is_dir():
                state_file = being_dir / 'being.json'
                if state_file.exists():
                    being_ids.append(being_dir.name)

        return being_ids

    def update_being_status(self, being: Being, status: BeingStatus) -> None:
        """Update a Being's status."""
        being.state.status = status
        self._save_being_state(being)

    def _get_being_storage_path(self, being_id: str, universe_id: str) -> Path:
        """Get the storage path for a Being."""
        return self.storage_base / 'universes' / universe_id / 'beings' / being_id
