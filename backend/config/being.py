"""Being configuration data models."""

from dataclasses import dataclass, field
from pathlib import Path
import json
from typing import Optional


@dataclass
class ModelConfiguration:
    primary_model: str = "claude-3-5-sonnet"
    memory_compression_model: str = "local-compressor"
    fallback_models: list[str] = field(default_factory=list)
    model_parameters: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'ModelConfiguration':
        return cls(
            primary_model=data.get('primary_model', 'claude-3-5-sonnet'),
            memory_compression_model=data.get('memory_compression_model', 'local-compressor'),
            fallback_models=data.get('fallback_models', []),
            model_parameters=data.get('model_parameters', {})
        )


@dataclass
class MemoryLayerConfig:
    profile: str
    trigger: str
    max_tokens: int
    description: str
    period_beats: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> 'MemoryLayerConfig':
        return cls(
            profile=data.get('profile', 'quality'),
            trigger=data.get('trigger', 'periodic'),
            max_tokens=data.get('max_tokens', 3000),
            description=data.get('description', ''),
            period_beats=data.get('period_beats')
        )


@dataclass
class MemoryCompressionConfig:
    layers: dict[str, MemoryLayerConfig] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'MemoryCompressionConfig':
        layers = {}
        for name, layer_data in data.get('layers', {}).items():
            layers[name] = MemoryLayerConfig.from_dict(layer_data)
        return cls(layers=layers)

    def get_layer(self, name: str) -> Optional[MemoryLayerConfig]:
        return self.layers.get(name)


@dataclass
class BeatConfiguration:
    max_concurrent_tools: int = 3
    resource_limits: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'BeatConfiguration':
        return cls(
            max_concurrent_tools=data.get('max_concurrent_tools', 3),
            resource_limits=data.get('resource_limits', {})
        )


@dataclass
class IdentityConfiguration:
    core_personality: str = ""
    ethical_boundaries: str = ""
    primary_goals: list[str] = field(default_factory=list)
    communication_style: str = ""
    primary_language: str = "zh"  # Primary language: "zh" for Chinese, "en" for English

    @classmethod
    def from_dict(cls, data: dict) -> 'IdentityConfiguration':
        return cls(
            core_personality=data.get('core_personality', ''),
            ethical_boundaries=data.get('ethical_boundaries', ''),
            primary_goals=data.get('primary_goals', []),
            communication_style=data.get('communication_style', ''),
            primary_language=data.get('primary_language', 'zh')
        )


@dataclass
class ToolConfiguration:
    enabled_tools: list[str] = field(default_factory=list)
    tool_permissions: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'ToolConfiguration':
        return cls(
            enabled_tools=data.get('enabled_tools', []),
            tool_permissions=data.get('tool_permissions', {})
        )

    def is_tool_enabled(self, tool_name: str) -> bool:
        return tool_name in self.enabled_tools

    def get_tool_permissions(self, tool_name: str) -> list[str]:
        return self.tool_permissions.get(tool_name, [])


@dataclass
class BeingConfig:
    being_id: str
    display_name: str
    description: str
    model_configuration: ModelConfiguration = field(default_factory=ModelConfiguration)
    memory_compression: MemoryCompressionConfig = field(default_factory=MemoryCompressionConfig)
    beat_configuration: BeatConfiguration = field(default_factory=BeatConfiguration)
    identity_configuration: IdentityConfiguration = field(default_factory=IdentityConfiguration)
    tool_configuration: ToolConfiguration = field(default_factory=ToolConfiguration)

    @classmethod
    def from_file(cls, path: Path) -> 'BeingConfig':
        with open(path, 'r') as f:
            data = json.load(f)

        return cls(
            being_id=data.get('being_id', ''),
            display_name=data.get('display_name', ''),
            description=data.get('description', ''),
            model_configuration=ModelConfiguration.from_dict(data.get('model_configuration', {})),
            memory_compression=MemoryCompressionConfig.from_dict(data.get('memory_compression', {})),
            beat_configuration=BeatConfiguration.from_dict(data.get('beat_configuration', {})),
            identity_configuration=IdentityConfiguration.from_dict(data.get('identity_configuration', {})),
            tool_configuration=ToolConfiguration.from_dict(data.get('tool_configuration', {}))
        )

    def get_simple_memory_period(self) -> int:
        """Get the period for Simple Memory compression (fixed at 16 beats)."""
        layer = self.memory_compression.get_layer('simple_memory')
        if layer and layer.period_beats:
            return layer.period_beats
        return 16  # Default as per architecture constraint

    def get_complex_memory_period(self) -> int:
        """Get the period for Complex Memory compression (default 256 beats)."""
        layer = self.memory_compression.get_layer('complex_memory')
        if layer and layer.period_beats:
            return layer.period_beats
        return 256  # Default
