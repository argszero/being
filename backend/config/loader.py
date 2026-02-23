"""Configuration loader singleton."""

from pathlib import Path
from typing import Optional

from .models import ModelsConfig
from .system import SystemConfig
from .being import BeingConfig


class ConfigLoader:
    """Singleton configuration loader for the Being system."""

    _instance: Optional['ConfigLoader'] = None

    def __new__(cls, config_dir: Optional[Path] = None) -> 'ConfigLoader':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, config_dir: Optional[Path] = None):
        if self._initialized:
            return

        if config_dir is None:
            # Default to config/ directory relative to project root
            self.config_dir = Path(__file__).parent.parent.parent / "config"
        else:
            self.config_dir = config_dir

        self._models_config: Optional[ModelsConfig] = None
        self._system_config: Optional[SystemConfig] = None
        self._being_configs: dict[str, BeingConfig] = {}

        self._initialized = True

    def load_all(self) -> None:
        """Load all configuration files."""
        self.load_models_config()
        self.load_system_config()
        self.load_being_configs()

    def load_models_config(self) -> ModelsConfig:
        """Load the models configuration."""
        path = self.config_dir / "models.json"
        self._models_config = ModelsConfig.from_file(path)
        return self._models_config

    def load_system_config(self) -> SystemConfig:
        """Load the system configuration."""
        path = self.config_dir / "system.json"
        self._system_config = SystemConfig.from_file(path)
        return self._system_config

    def load_being_configs(self) -> dict[str, BeingConfig]:
        """Load all Being configurations from the beings/ directory."""
        beings_dir = self.config_dir / "beings"
        if not beings_dir.exists():
            return {}

        for config_file in beings_dir.glob("*.json"):
            try:
                config = BeingConfig.from_file(config_file)
                self._being_configs[config.being_id] = config
            except Exception as e:
                print(f"Warning: Failed to load Being config from {config_file}: {e}")

        return self._being_configs

    def get_models_config(self) -> ModelsConfig:
        """Get the models configuration (load if not already loaded)."""
        if self._models_config is None:
            return self.load_models_config()
        return self._models_config

    def get_system_config(self) -> SystemConfig:
        """Get the system configuration (load if not already loaded)."""
        if self._system_config is None:
            return self.load_system_config()
        return self._system_config

    def get_being_config(self, being_id: str) -> Optional[BeingConfig]:
        """Get a specific Being configuration."""
        if being_id not in self._being_configs:
            # Try to load it from file
            config_file = self.config_dir / "beings" / f"{being_id}.json"
            if config_file.exists():
                try:
                    config = BeingConfig.from_file(config_file)
                    self._being_configs[being_id] = config
                except Exception as e:
                    print(f"Warning: Failed to load Being config for {being_id}: {e}")

        return self._being_configs.get(being_id)

    def get_all_being_configs(self) -> dict[str, BeingConfig]:
        """Get all Being configurations."""
        if not self._being_configs:
            return self.load_being_configs()
        return self._being_configs

    def reload(self) -> None:
        """Reload all configurations."""
        self._models_config = None
        self._system_config = None
        self._being_configs = {}
        self.load_all()


# Global singleton instance
def get_config_loader(config_dir: Optional[Path] = None) -> ConfigLoader:
    """Get the global configuration loader instance."""
    return ConfigLoader(config_dir)
