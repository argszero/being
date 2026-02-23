"""Model configuration data models."""

from dataclasses import dataclass, field
from typing import Any, Optional
from pathlib import Path
import json
import os
import re


@dataclass
class ModelCapabilities:
    text: bool = True
    multimodal: bool = False
    max_context_tokens: int = 128000
    supports_tools: bool = True
    supports_streaming: bool = True
    specialized_for: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> 'ModelCapabilities':
        return cls(
            text=data.get('text', True),
            multimodal=data.get('multimodal', False),
            max_context_tokens=data.get('max_context_tokens', 128000),
            supports_tools=data.get('supports_tools', True),
            supports_streaming=data.get('supports_streaming', True),
            specialized_for=data.get('specialized_for', [])
        )


@dataclass
class ModelPerformance:
    avg_response_time_ms: int = 3000
    cost_per_1k_input_tokens: float = 0.0
    cost_per_1k_output_tokens: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> 'ModelPerformance':
        return cls(
            avg_response_time_ms=data.get('avg_response_time_ms', 3000),
            cost_per_1k_input_tokens=data.get('cost_per_1k_input_tokens', 0.0),
            cost_per_1k_output_tokens=data.get('cost_per_1k_output_tokens', 0.0)
        )


@dataclass
class ModelUsageLimits:
    max_requests_per_minute: int = 100
    max_tokens_per_minute: int = 100000

    @classmethod
    def from_dict(cls, data: dict) -> 'ModelUsageLimits':
        return cls(
            max_requests_per_minute=data.get('max_requests_per_minute', 100),
            max_tokens_per_minute=data.get('max_tokens_per_minute', 100000)
        )


@dataclass
class ModelConfig:
    id: str
    type: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: Optional[str] = None
    model_path: Optional[str] = None
    quantization: Optional[str] = None
    capabilities: ModelCapabilities = field(default_factory=ModelCapabilities)
    performance: ModelPerformance = field(default_factory=ModelPerformance)
    usage_limits: ModelUsageLimits = field(default_factory=ModelUsageLimits)

    @classmethod
    def from_dict(cls, id: str, data: dict) -> 'ModelConfig':
        # Resolve environment variables in api_key
        api_key = data.get('api_key', '')
        if api_key:
            match = re.match(r'^\$\{(.+)\}$', api_key)
            if match:
                env_var = match.group(1)
                api_key = os.environ.get(env_var, '')

        return cls(
            id=id,
            type=data.get('type', 'anthropic'),
            api_key=api_key,
            base_url=data.get('base_url'),
            model_name=data.get('model_name'),
            model_path=data.get('model_path'),
            quantization=data.get('quantization'),
            capabilities=ModelCapabilities.from_dict(data.get('capabilities', {})),
            performance=ModelPerformance.from_dict(data.get('performance', {})),
            usage_limits=ModelUsageLimits.from_dict(data.get('usage_limits', {}))
        )


@dataclass
class CompressionProfile:
    name: str
    model: str
    temperature: float = 0.1
    max_tokens: int = 2000

    @classmethod
    def from_dict(cls, name: str, data: dict) -> 'CompressionProfile':
        return cls(
            name=name,
            model=data.get('model', 'claude-3-5-sonnet'),
            temperature=data.get('temperature', 0.1),
            max_tokens=data.get('max_tokens', 2000)
        )


@dataclass
class ModelsConfig:
    models: dict[str, ModelConfig] = field(default_factory=dict)
    compression_profiles: dict[str, CompressionProfile] = field(default_factory=dict)
    defaults: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: Path) -> 'ModelsConfig':
        with open(path, 'r') as f:
            data = json.load(f)

        models = {
            id: ModelConfig.from_dict(id, mdata)
            for id, mdata in data.get('models', {}).items()
        }

        profiles = {
            name: CompressionProfile.from_dict(name, pdata)
            for name, pdata in data.get('compression_profiles', {}).items()
        }

        return cls(
            models=models,
            compression_profiles=profiles,
            defaults=data.get('defaults', {})
        )

    def get_model(self, model_id: str) -> Optional[ModelConfig]:
        return self.models.get(model_id)

    def get_compression_profile(self, profile_name: str) -> Optional[CompressionProfile]:
        return self.compression_profiles.get(profile_name)

    def get_default_primary_model(self) -> Optional[str]:
        return self.defaults.get('primary_model')

    def get_default_compression_model(self) -> Optional[str]:
        return self.defaults.get('memory_compression_model')
