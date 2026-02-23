"""Complex Memory - Medium-decay memory layer with 16-ary tree structure."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .tree_utils import HexTreeNode, HexTreeUtils
from .compression import CompressionEngine, MediumDecayRule


@dataclass
class ComplexMemoryNode(HexTreeNode):
    """A node in the Complex Memory tree."""
    importance_score: float = 0.5  # 0-1 score for how important this memory is
    key_patterns: list[str] = None
    last_updated: int = 0

    def __post_init__(self):
        if self.key_patterns is None:
            self.key_patterns = []

    def to_dict(self) -> dict:
        data = super().to_dict()
        data['importance_score'] = self.importance_score
        data['key_patterns'] = self.key_patterns
        data['last_updated'] = self.last_updated
        return data

    @classmethod
    def from_dict(cls, data: dict) -> 'ComplexMemoryNode':
        return cls(
            node_id=data['node_id'],
            range_start=data['range_start'],
            range_end=data['range_end'],
            content=data['content'],
            children=data.get('children', []),
            depth=data.get('depth', 0),
            importance_score=data.get('importance_score', 0.5),
            key_patterns=data.get('key_patterns', []),
            last_updated=data.get('last_updated', 0)
        )


class ComplexMemory:
    """
    Complex Memory layer - medium-decay view of complete history.
    - Updated every 256 beats automatically + LLM-triggered
    - Uses quality model for compression
    - Preserves important patterns and key experiences
    """

    BRANCH_FACTOR = 16
    DEFAULT_UPDATE_PERIOD = 256  # 16^2

    def __init__(self, storage_path: Path, update_period: int = DEFAULT_UPDATE_PERIOD):
        self.storage_path = storage_path
        self.tree_file = storage_path / 'complex_memory_tree.json'
        self.nodes: dict[str, ComplexMemoryNode] = {}
        self.metadata: dict = {}
        self.compression_engine = CompressionEngine(MediumDecayRule())
        self.update_period = update_period
        self._loaded = False

    def load(self) -> None:
        """Load the Complex Memory tree from storage."""
        if self.tree_file.exists():
            try:
                with open(self.tree_file, 'r') as f:
                    content = f.read().strip()
                    if content:
                        data = json.loads(content)
                        self.metadata = data.get('metadata', {})
                        self.nodes = {
                            node_id: ComplexMemoryNode.from_dict(node_data)
                            for node_id, node_data in data.get('nodes', {}).items()
                        }
                    else:
                        # Empty file, initialize empty tree
                        self._init_empty_tree()
            except (json.JSONDecodeError, IOError):
                # Corrupted or unreadable file, initialize empty tree
                self._init_empty_tree()
        else:
            # Initialize empty tree
            self._init_empty_tree()

        self._loaded = True

    def _init_empty_tree(self) -> None:
        """Initialize an empty tree with default metadata."""
        self.metadata = {
            'branch_factor': self.BRANCH_FACTOR,
            'total_beats': 0,
            'tree_depth': 0,
            'compression_rule': 'medium_decay',
            'update_period': self.update_period
        }
        self.nodes = {}

    def save(self) -> None:
        """Save the Complex Memory tree to storage."""
        self.storage_path.mkdir(parents=True, exist_ok=True)

        data = {
            'metadata': self.metadata,
            'nodes': {
                node_id: node.to_dict()
                for node_id, node in self.nodes.items()
            }
        }

        with open(self.tree_file, 'w') as f:
            json.dump(data, f, indent=2)

    def get_root_content(self) -> str:
        """Get the root node content (medium-decay view of complete history)."""
        if 'root' in self.nodes:
            return self.nodes['root'].content
        return ""

    def add_important_experience(self, beat: int, content: str, key_patterns: list[str], importance: float = 0.8) -> None:
        """Add an important experience to Complex Memory (LLM-triggered)."""
        leaf_index = HexTreeUtils.get_leaf_index_for_beat(beat)
        node_id = f"leaf_{leaf_index}"

        if node_id in self.nodes:
            node = self.nodes[node_id]
            node.content += f"\n[Beat {beat}] {content}"
            node.key_patterns.extend(key_patterns)
            node.importance_score = max(node.importance_score, importance)
            node.last_updated = beat
        else:
            range_start, range_end = HexTreeUtils.get_leaf_range(leaf_index)
            node = ComplexMemoryNode(
                node_id=node_id,
                range_start=range_start,
                range_end=range_end,
                content=f"[Beat {beat}] {content}",
                children=[],
                depth=0,
                importance_score=importance,
                key_patterns=key_patterns,
                last_updated=beat
            )
            self.nodes[node_id] = node

    def update_tree(self, current_beat: int) -> None:
        """
        Update the tree from leaf to root.
        Called periodically and on LLM trigger.
        """
        leaf_indices = set()
        for node_id, node in self.nodes.items():
            if node_id.startswith('leaf_') and node.content:
                leaf_index = int(node_id.split('_')[1])
                leaf_indices.add(leaf_index)

        if not leaf_indices:
            return

        max_leaf_index = max(leaf_indices)
        max_depth = HexTreeUtils.calculate_depth((max_leaf_index + 1) * self.BRANCH_FACTOR)

        for depth in range(1, max_depth + 1):
            self._compress_level(depth, leaf_indices)

        self.metadata['total_beats'] = current_beat
        self.metadata['tree_depth'] = max_depth

    def _compress_level(self, depth: int, leaf_indices: set) -> None:
        """Compress all nodes at a given depth level."""
        parents = {}

        for leaf_index in leaf_indices:
            parent_index = leaf_index
            for _ in range(depth):
                parent_index = parent_index // self.BRANCH_FACTOR

            parent_id = HexTreeUtils.generate_node_id(depth, parent_index)

            if parent_id not in parents:
                parents[parent_id] = []
            parents[parent_id].append(leaf_index)

        for parent_id, child_leaf_indices in parents.items():
            child_nodes = []
            key_patterns = []
            total_importance = 0

            for leaf_index in sorted(child_leaf_indices)[:self.BRANCH_FACTOR]:
                if depth == 1:
                    node_id = f"leaf_{leaf_index}"
                else:
                    child_index = leaf_index
                    for _ in range(depth - 1):
                        child_index = child_index // self.BRANCH_FACTOR
                    node_id = HexTreeUtils.generate_node_id(depth - 1, child_index)

                if node_id in self.nodes:
                    node = self.nodes[node_id]
                    child_nodes.append(node)
                    key_patterns.extend(getattr(node, 'key_patterns', []))
                    total_importance += getattr(node, 'importance_score', 0.5)

            if len(child_nodes) >= 2:
                compressed_content = self.compression_engine.compress_nodes(child_nodes)

                range_start = min(n.range_start for n in child_nodes)
                range_end = max(n.range_end for n in child_nodes)
                avg_importance = total_importance / len(child_nodes)

                parent_node = ComplexMemoryNode(
                    node_id=parent_id,
                    range_start=range_start,
                    range_end=range_end,
                    content=compressed_content,
                    children=[n.node_id for n in child_nodes],
                    depth=depth,
                    importance_score=avg_importance,
                    key_patterns=list(set(key_patterns)),
                    last_updated=max(n.last_updated for n in child_nodes)
                )
                self.nodes[parent_id] = parent_node

        if parents:
            max_parent_depth = max(
                int(pid.split('_')[1][1:])
                for pid in parents.keys()
            )
            max_parent_index = max(
                int(pid.split('_')[2][1:])
                for pid in parents.keys()
                if int(pid.split('_')[1][1:]) == max_parent_depth
            )
            root_id = HexTreeUtils.generate_node_id(max_parent_depth, max_parent_index)

            if root_id in self.nodes:
                root_node = self.nodes.pop(root_id)
                root_node.node_id = 'root'
                self.nodes['root'] = root_node

    def should_auto_update(self, current_beat: int) -> bool:
        """Check if Complex Memory should auto-update at this beat."""
        return current_beat > 0 and current_beat % self.update_period == 0

    def get_important_patterns(self) -> list[str]:
        """Get key patterns from the root node."""
        if 'root' in self.nodes:
            return self.nodes['root'].key_patterns
        return []
