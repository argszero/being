"""Hexadecimal (16-ary) Tree utilities for memory compression."""

from dataclasses import dataclass, field
from typing import Optional
import json


@dataclass
class HexTreeNode:
    """A node in the 16-ary tree."""
    node_id: str
    range_start: int  # Start beat of this node's range
    range_end: int    # End beat of this node's range
    content: str      # Compressed content
    children: list[str] = field(default_factory=list)  # IDs of child nodes
    depth: int = 0

    def is_leaf(self) -> bool:
        """Check if this is a leaf node."""
        return len(self.children) == 0

    def get_range_size(self) -> int:
        """Get the size of the range this node covers."""
        return self.range_end - self.range_start + 1

    def to_dict(self) -> dict:
        return {
            'node_id': self.node_id,
            'range_start': self.range_start,
            'range_end': self.range_end,
            'content': self.content,
            'children': self.children,
            'depth': self.depth
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'HexTreeNode':
        return cls(
            node_id=data['node_id'],
            range_start=data['range_start'],
            range_end=data['range_end'],
            content=data['content'],
            children=data.get('children', []),
            depth=data.get('depth', 0)
        )


class HexTreeUtils:
    """Utilities for 16-ary tree operations."""

    BRANCH_FACTOR = 16

    @classmethod
    def calculate_depth(cls, total_beats: int) -> int:
        """Calculate the depth needed for a given number of beats."""
        if total_beats <= 0:
            return 0
        import math
        return max(1, int(math.ceil(math.log(total_beats, cls.BRANCH_FACTOR))))

    @classmethod
    def get_leaf_range(cls, leaf_index: int) -> tuple[int, int]:
        """Get the beat range for a leaf node."""
        start = leaf_index * cls.BRANCH_FACTOR + 1
        end = start + cls.BRANCH_FACTOR - 1
        return start, end

    @classmethod
    def get_leaf_index_for_beat(cls, beat: int) -> int:
        """Get the leaf index that contains a given beat."""
        return (beat - 1) // cls.BRANCH_FACTOR

    @classmethod
    def generate_node_id(cls, depth: int, index: int) -> str:
        """Generate a node ID based on depth and index."""
        return f"node_d{depth}_i{index}"

    @classmethod
    def get_parent_id(cls, node_id: str) -> Optional[str]:
        """Calculate the parent node ID from a child node ID."""
        # Parse node_d{depth}_i{index}
        parts = node_id.split('_')
        if len(parts) != 3 or not parts[1].startswith('d') or not parts[2].startswith('i'):
            return None

        depth = int(parts[1][1:])
        index = int(parts[2][1:])

        if depth <= 0:
            return None

        parent_depth = depth - 1
        parent_index = index // cls.BRANCH_FACTOR

        return cls.generate_node_id(parent_depth, parent_index)

    @classmethod
    def get_child_indices(cls, parent_index: int) -> list[int]:
        """Get the indices of all children for a parent index."""
        start = parent_index * cls.BRANCH_FACTOR
        return list(range(start, start + cls.BRANCH_FACTOR))

    @classmethod
    def get_path_to_root(cls, leaf_index: int, max_depth: int) -> list[tuple[int, int]]:
        """Get the path from a leaf to the root as list of (depth, index) tuples."""
        path = []
        current_depth = max_depth
        current_index = leaf_index

        while current_depth >= 0:
            path.append((current_depth, current_index))
            current_index = current_index // cls.BRANCH_FACTOR
            current_depth -= 1

        return path
