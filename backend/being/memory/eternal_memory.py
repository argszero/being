"""Eternal Memory - Slow-decay memory layer with 16-ary tree structure."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .tree_utils import HexTreeNode, HexTreeUtils
from .compression import CompressionEngine, SlowDecayRule


@dataclass
class EternalMemoryNode(HexTreeNode):
    """A node in the Eternal Memory tree."""
    core_values: list[str] = field(default_factory=list)
    identity_elements: list[str] = field(default_factory=list)
    last_updated: int = 0

    def to_dict(self) -> dict:
        data = super().to_dict()
        data['core_values'] = self.core_values
        data['identity_elements'] = self.identity_elements
        data['last_updated'] = self.last_updated
        return data

    @classmethod
    def from_dict(cls, data: dict) -> 'EternalMemoryNode':
        return cls(
            node_id=data['node_id'],
            range_start=data['range_start'],
            range_end=data['range_end'],
            content=data['content'],
            children=data.get('children', []),
            depth=data.get('depth', 0),
            core_values=data.get('core_values', []),
            identity_elements=data.get('identity_elements', []),
            last_updated=data.get('last_updated', 0)
        )


class EternalMemory:
    """
    Eternal Memory layer - slow-decay view of complete history.
    - Updated only on LLM trigger (rarely)
    - Uses quality model for compression
    - Preserves core identity and values (almost no decay)
    """

    BRANCH_FACTOR = 16

    def __init__(self, storage_path: Path):
        self.storage_path = storage_path
        self.tree_file = storage_path / 'eternal_memory_tree.json'
        self.nodes: dict[str, EternalMemoryNode] = {}
        self.metadata: dict = {}
        self.compression_engine = CompressionEngine(SlowDecayRule())
        self._loaded = False

    def load(self) -> None:
        """Load the Eternal Memory tree from storage."""
        if self.tree_file.exists():
            try:
                with open(self.tree_file, 'r') as f:
                    content = f.read().strip()
                    if content:
                        data = json.loads(content)
                        self.metadata = data.get('metadata', {})
                        self.nodes = {
                            node_id: EternalMemoryNode.from_dict(node_data)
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
            'compression_rule': 'slow_decay',
            'update_count': 0
        }
        self.nodes = {}

    def save(self) -> None:
        """Save the Eternal Memory tree to storage."""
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
        """Get the root node content (slow-decay view of complete history - core identity)."""
        if 'root' in self.nodes:
            return self.nodes['root'].content
        return ""

    def update_core_identity(self, beat: int, reason: str, identity_updates: list[str],
                           core_values: list[str], llm_client=None) -> None:
        """
        Update core identity (LLM-triggered only).
        This is called rarely, only when fundamental identity changes occur.
        """
        # Create a leaf node with the new identity information
        leaf_index = HexTreeUtils.get_leaf_index_for_beat(beat)
        node_id = f"leaf_{leaf_index}"

        content = f"Identity update at beat {beat}: {reason}\n"
        content += f"Updates: {' | '.join(identity_updates)}"

        if node_id in self.nodes:
            node = self.nodes[node_id]
            node.content += f"\n{content}"
            node.core_values = list(set(node.core_values + core_values))
            node.identity_elements.extend(identity_updates)
            node.last_updated = beat
        else:
            range_start, range_end = HexTreeUtils.get_leaf_range(leaf_index)
            node = EternalMemoryNode(
                node_id=node_id,
                range_start=range_start,
                range_end=range_end,
                content=content,
                children=[],
                depth=0,
                core_values=core_values,
                identity_elements=identity_updates,
                last_updated=beat
            )
            self.nodes[node_id] = node

        # Update tree structure
        self.update_tree(beat)

        # Update metadata
        self.metadata['total_beats'] = beat
        self.metadata['update_count'] = self.metadata.get('update_count', 0) + 1

    def update_tree(self, current_beat: int) -> None:
        """
        Update the tree from leaf to root.
        Called only when LLM triggers core identity update.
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
            all_core_values = []
            all_identity_elements = []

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
                    all_core_values.extend(getattr(node, 'core_values', []))
                    all_identity_elements.extend(getattr(node, 'identity_elements', []))

            if len(child_nodes) >= 2:
                compressed_content = self.compression_engine.compress_nodes(child_nodes)

                range_start = min(n.range_start for n in child_nodes)
                range_end = max(n.range_end for n in child_nodes)

                parent_node = EternalMemoryNode(
                    node_id=parent_id,
                    range_start=range_start,
                    range_end=range_end,
                    content=compressed_content,
                    children=[n.node_id for n in child_nodes],
                    depth=depth,
                    core_values=list(set(all_core_values)),
                    identity_elements=list(set(all_identity_elements)),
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

    def get_core_identity(self) -> dict:
        """Get the core identity information from root."""
        if 'root' not in self.nodes:
            return {
                'core_identity': '',
                'core_values': [],
                'identity_elements': []
            }

        root = self.nodes['root']
        return {
            'core_identity': root.content,
            'core_values': root.core_values,
            'identity_elements': root.identity_elements
        }
