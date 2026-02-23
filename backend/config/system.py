"""System configuration data models."""

from dataclasses import dataclass, field
from pathlib import Path
import json
import os


@dataclass
class BeatExecutionConfig:
    description: str = "Beat has no global timeout"
    tool_completion_guarantee: str = "All tools must guarantee completion through internal timeouts"

    @classmethod
    def from_dict(cls, data: dict) -> 'BeatExecutionConfig':
        return cls(
            description=data.get('description', ''),
            tool_completion_guarantee=data.get('tool_completion_guarantee', '')
        )


@dataclass
class TimelineConfig:
    scheduling_strategy: str = "round_robin"
    max_concurrent_beings: int = 10
    beat_execution: BeatExecutionConfig = field(default_factory=BeatExecutionConfig)

    @classmethod
    def from_dict(cls, data: dict) -> 'TimelineConfig':
        return cls(
            scheduling_strategy=data.get('scheduling_strategy', 'round_robin'),
            max_concurrent_beings=data.get('max_concurrent_beings', 10),
            beat_execution=BeatExecutionConfig.from_dict(data.get('beat_execution', {}))
        )


@dataclass
class StorageConfig:
    type: str = "filesystem"
    base_path: str = "~/.being"
    compression: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> 'StorageConfig':
        return cls(
            type=data.get('type', 'filesystem'),
            base_path=data.get('base_path', '~/.being'),
            compression=data.get('compression', True)
        )

    def get_expanded_base_path(self) -> Path:
        path = self.base_path
        if path.startswith('~'):
            path = os.path.expanduser(path)
        return Path(path)


@dataclass
class LoggingConfig:
    level: str = "info"
    format: str = "json"
    output: str = "file://logs/being.log"

    @classmethod
    def from_dict(cls, data: dict) -> 'LoggingConfig':
        return cls(
            level=data.get('level', 'info'),
            format=data.get('format', 'json'),
            output=data.get('output', 'file://logs/being.log')
        )


@dataclass
class MetricsConfig:
    enabled: bool = True
    prometheus_port: int = 9090

    @classmethod
    def from_dict(cls, data: dict) -> 'MetricsConfig':
        return cls(
            enabled=data.get('enabled', True),
            prometheus_port=data.get('prometheus_port', 9090)
        )


@dataclass
class MonitoringConfig:
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    metrics: MetricsConfig = field(default_factory=MetricsConfig)

    @classmethod
    def from_dict(cls, data: dict) -> 'MonitoringConfig':
        return cls(
            logging=LoggingConfig.from_dict(data.get('logging', {})),
            metrics=MetricsConfig.from_dict(data.get('metrics', {}))
        )


@dataclass
class ApiAuthenticationConfig:
    enabled: bool = False
    jwt_secret: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> 'ApiAuthenticationConfig':
        jwt_secret = data.get('jwt_secret', '')
        if jwt_secret.startswith('${') and jwt_secret.endswith('}'):
            env_var = jwt_secret[2:-1]
            jwt_secret = os.environ.get(env_var, '')

        return cls(
            enabled=data.get('enabled', False),
            jwt_secret=jwt_secret
        )


@dataclass
class RateLimitingConfig:
    enabled: bool = True
    requests_per_minute: int = 100

    @classmethod
    def from_dict(cls, data: dict) -> 'RateLimitingConfig':
        return cls(
            enabled=data.get('enabled', True),
            requests_per_minute=data.get('requests_per_minute', 100)
        )


@dataclass
class SecurityConfig:
    api_authentication: ApiAuthenticationConfig = field(default_factory=ApiAuthenticationConfig)
    rate_limiting: RateLimitingConfig = field(default_factory=RateLimitingConfig)

    @classmethod
    def from_dict(cls, data: dict) -> 'SecurityConfig':
        return cls(
            api_authentication=ApiAuthenticationConfig.from_dict(data.get('api_authentication', {})),
            rate_limiting=RateLimitingConfig.from_dict(data.get('rate_limiting', {}))
        )


@dataclass
class SystemConfig:
    timeline: TimelineConfig = field(default_factory=TimelineConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)

    @classmethod
    def from_file(cls, path: Path) -> 'SystemConfig':
        with open(path, 'r') as f:
            data = json.load(f)

        return cls(
            timeline=TimelineConfig.from_dict(data.get('timeline', {})),
            storage=StorageConfig.from_dict(data.get('storage', {})),
            monitoring=MonitoringConfig.from_dict(data.get('monitoring', {})),
            security=SecurityConfig.from_dict(data.get('security', {}))
        )
