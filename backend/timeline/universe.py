"""Universe management for Being system."""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass
class Universe:
    """A Universe - isolated container for Beings."""
    id: str
    name: str
    description: str
    created_at: datetime
    storage_path: Path
    timeline_state: dict = field(default_factory=dict)

    @classmethod
    def create_new(cls, name: str, description: str, storage_base: Path, universe_id: Optional[str] = None) -> 'Universe':
        """Create a new Universe."""
        if universe_id is None:
            universe_id = str(uuid.uuid4())[:8]

        storage_path = storage_base / 'universes' / universe_id
        storage_path.mkdir(parents=True, exist_ok=True)

        universe = cls(
            id=universe_id,
            name=name,
            description=description,
            created_at=datetime.utcnow(),
            storage_path=storage_path,
            timeline_state={
                'current_beat': 0,
                'active_being': None,
                'being_order': [],
                'is_running': False
            }
        )

        # Save universe configuration
        universe.save_config()
        return universe

    @classmethod
    def load(cls, universe_id: str, storage_base: Path) -> Optional['Universe']:
        """Load a Universe from storage."""
        storage_path = storage_base / 'universes' / universe_id
        config_file = storage_path / 'universe.json'

        if not config_file.exists():
            return None

        with open(config_file, 'r') as f:
            data = json.load(f)

        return cls(
            id=universe_id,
            name=data.get('name', 'Unnamed Universe'),
            description=data.get('description', ''),
            created_at=datetime.fromisoformat(data.get('created_at', datetime.utcnow().isoformat())),
            storage_path=storage_path,
            timeline_state=data.get('timeline_state', {})
        )

    def save_config(self) -> None:
        """Save Universe configuration."""
        config_file = self.storage_path / 'universe.json'
        with open(config_file, 'w') as f:
            json.dump({
                'id': self.id,
                'name': self.name,
                'description': self.description,
                'created_at': self.created_at.isoformat(),
                'timeline_state': self.timeline_state
            }, f, indent=2)

    def get_beings_path(self) -> Path:
        """Get the path to the beings directory."""
        return self.storage_path / 'beings'

    def get_timeline_path(self) -> Path:
        """Get the path to the timeline state directory."""
        return self.storage_path / 'timeline'


class UniverseManager:
    """Manager for all Universes in the system."""

    def __init__(self, storage_base: Path):
        self.storage_base = storage_base
        self.universes: dict[str, Universe] = {}
        self._discover_universes()

    def _discover_universes(self) -> None:
        """Discover all existing Universes in storage."""
        universes_dir = self.storage_base / 'universes'
        if not universes_dir.exists():
            return

        for universe_dir in universes_dir.iterdir():
            if universe_dir.is_dir():
                config_file = universe_dir / 'universe.json'
                if config_file.exists():
                    try:
                        universe = Universe.load(universe_dir.name, self.storage_base)
                        if universe:
                            self.universes[universe.id] = universe
                    except Exception as e:
                        print(f"Warning: Failed to load Universe {universe_dir.name}: {e}")

    def create_universe(self, name: str, description: str = "") -> Universe:
        """Create a new Universe."""
        universe = Universe.create_new(name, description, self.storage_base)
        self.universes[universe.id] = universe
        return universe

    def get_universe(self, universe_id: str) -> Optional[Universe]:
        """Get a Universe by ID."""
        return self.universes.get(universe_id)

    def list_universes(self) -> list[Universe]:
        """List all Universes."""
        return list(self.universes.values())

    def delete_universe(self, universe_id: str) -> bool:
        """Delete a Universe and all its data."""
        import shutil

        if universe_id not in self.universes:
            return False

        universe = self.universes[universe_id]
        if universe.storage_path.exists():
            shutil.rmtree(universe.storage_path)

        del self.universes[universe_id]
        return True
