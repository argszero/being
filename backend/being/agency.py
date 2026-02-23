"""Agency engine for Being - Action execution and decision making."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .models import ToolResult
from .memory import ComplexMemory, EternalMemory


@dataclass
class ToolDefinition:
    """Definition of a tool available to a Being."""
    name: str
    description: str
    parameters: dict
    required_permissions: list[str] = field(default_factory=list)
    max_execution_time_ms: int = 30000  # Internal timeout for tool completion

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "required_permissions": self.required_permissions
        }


class Tool(ABC):
    """Abstract base class for tools."""

    def __init__(self, definition: ToolDefinition):
        self.definition = definition

    @abstractmethod
    async def execute(self, **params) -> Any:
        """Execute the tool with given parameters."""
        pass

    def validate_permissions(self, permissions: list[str]) -> bool:
        """Check if the caller has required permissions."""
        return all(
            perm in permissions
            for perm in self.definition.required_permissions
        )


@dataclass
class MemoryCompressionTool(Tool):
    """Tool for compressing Complex Memory (LLM-triggered)."""

    complex_memory: ComplexMemory = None

    def __init__(self, complex_memory: ComplexMemory):
        super().__init__(ToolDefinition(
            name="compress_complex_memory",
            description="Integrate important learning into Complex Memory. Call when discovering valuable insights, important patterns, or key experiences.",
            parameters={
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Why update long-term memory now? What important information was discovered?"
                    },
                    "key_insights": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Key insights to integrate into long-term memory (3-5 items)"
                    }
                },
                "required": ["reason", "key_insights"]
            },
            required_permissions=["compress_complex_memory"]
        ))
        self.complex_memory = complex_memory

    async def execute(self, reason: str, key_insights: list[str]) -> dict:
        """Execute complex memory compression."""
        # Add important experience to Complex Memory
        content = f"Reason: {reason}\nKey Insights: {' | '.join(key_insights)}"

        # Use current beat from memory metadata if available
        current_beat = self.complex_memory.metadata.get('total_beats', 0)

        self.complex_memory.add_important_experience(
            beat=current_beat,
            content=content,
            key_patterns=key_insights,
            importance=0.8
        )

        # Update tree
        self.complex_memory.update_tree(current_beat)
        self.complex_memory.save()

        return {
            "success": True,
            "message": f"Complex Memory updated with {len(key_insights)} insights",
            "insights": key_insights
        }


@dataclass
class CoreMemoryCompressionTool(Tool):
    """Tool for compressing Eternal/Core Memory (LLM-triggered, rarely used)."""

    eternal_memory: EternalMemory = None

    def __init__(self, eternal_memory: EternalMemory):
        super().__init__(ToolDefinition(
            name="compress_core_memory",
            description="Update core identity and values. Only call when fundamental identity changes occur: explicitly told personality traits, major value impact, or qualitative self-awareness shift.",
            parameters={
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Why does core identity need updating? What fundamental change occurred?"
                    },
                    "identity_updates": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Core identity updates (use with caution)"
                    },
                    "core_values": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Core values to preserve"
                    }
                },
                "required": ["reason", "identity_updates"]
            },
            required_permissions=["compress_core_memory"]
        ))
        self.eternal_memory = eternal_memory

    async def execute(self, reason: str, identity_updates: list[str],
                     core_values: list[str] = None) -> dict:
        """Execute core memory compression."""
        core_values = core_values or []

        current_beat = self.eternal_memory.metadata.get('total_beats', 0)

        self.eternal_memory.update_core_identity(
            beat=current_beat,
            reason=reason,
            identity_updates=identity_updates,
            core_values=core_values
        )

        self.eternal_memory.save()

        return {
            "success": True,
            "message": f"Core Memory updated with {len(identity_updates)} identity elements",
            "identity_updates": identity_updates,
            "core_values": core_values
        }


class FileReadTool(Tool):
    """Tool for reading files."""

    def __init__(self):
        super().__init__(ToolDefinition(
            name="file_read",
            description="Read the contents of a file",
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to read"
                    }
                },
                "required": ["path"]
            },
            required_permissions=["file_operations.read"],
            max_execution_time_ms=5000
        ))

    async def execute(self, path: str) -> dict:
        """Read a file."""
        try:
            file_path = Path(path)
            if not file_path.exists():
                return {
                    "success": False,
                    "error": f"File not found: {path}"
                }

            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            return {
                "success": True,
                "content": content,
                "path": str(file_path.absolute())
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }


class ToolRegistry:
    """Registry of available tools."""

    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool."""
        self._tools[tool.definition.name] = tool

    def get(self, name: str) -> Optional[Tool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[ToolDefinition]:
        """List all registered tool definitions."""
        return [tool.definition for tool in self._tools.values()]

    def has_tool(self, name: str) -> bool:
        """Check if a tool is registered."""
        return name in self._tools


class AgencyEngine:
    """
    Agency engine for Being.
    - Manages tool registry
    - Executes tool calls
    - Makes response decisions
    """

    def __init__(self, tool_registry: ToolRegistry, permissions: list[str] = None):
        self.tool_registry = tool_registry
        self.permissions = permissions or []
        self.execution_history: list[ToolResult] = []

    async def execute_tool(self, tool_name: str, params: dict, beat: int) -> ToolResult:
        """
        Execute a tool call.
        - Validates permissions
        - Executes within internal timeout
        - Records result
        """
        start_time = datetime.utcnow()

        # Get tool
        tool = self.tool_registry.get(tool_name)
        if not tool:
            return ToolResult(
                tool_call_id=str(datetime.utcnow().timestamp()),
                beat=beat,
                timestamp=start_time,
                tool_name=tool_name,
                result=None,
                success=False,
                error_message=f"Tool not found: {tool_name}"
            )

        # Validate permissions
        if not tool.validate_permissions(self.permissions):
            return ToolResult(
                tool_call_id=str(datetime.utcnow().timestamp()),
                beat=beat,
                timestamp=start_time,
                tool_name=tool_name,
                result=None,
                success=False,
                error_message=f"Missing required permissions for {tool_name}"
            )

        # Execute tool
        try:
            result = await tool.execute(**params)

            end_time = datetime.utcnow()
            execution_time_ms = int((end_time - start_time).total_seconds() * 1000)

            tool_result = ToolResult(
                tool_call_id=str(datetime.utcnow().timestamp()),
                beat=beat,
                timestamp=start_time,
                tool_name=tool_name,
                result=result,
                success=result.get("success", True) if isinstance(result, dict) else True,
                error_message=result.get("error") if isinstance(result, dict) else None,
                execution_time_ms=execution_time_ms
            )

            self.execution_history.append(tool_result)
            return tool_result

        except Exception as e:
            end_time = datetime.utcnow()
            execution_time_ms = int((end_time - start_time).total_seconds() * 1000)

            return ToolResult(
                tool_call_id=str(datetime.utcnow().timestamp()),
                beat=beat,
                timestamp=start_time,
                tool_name=tool_name,
                result=None,
                success=False,
                error_message=str(e),
                execution_time_ms=execution_time_ms
            )

    def get_tool_definitions_for_llm(self) -> list[dict]:
        """Get tool definitions formatted for LLM."""
        return [
            tool.to_dict()
            for tool in self.tool_registry.list_tools()
        ]
