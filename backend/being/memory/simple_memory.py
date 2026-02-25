"""Simple Memory - Fast-decay memory layer with 16-ary tree structure."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Callable

from .tree_utils import HexTreeNode, HexTreeUtils
from .compression import CompressionEngine, FastDecayRule, CompressionResult


@dataclass
class SimpleMemoryNode(HexTreeNode):
    """A node in the Simple Memory tree."""
    last_updated: int = 0  # Beat number when last updated

    def to_dict(self) -> dict:
        data = super().to_dict()
        data['last_updated'] = self.last_updated
        return data

    @classmethod
    def from_dict(cls, data: dict) -> 'SimpleMemoryNode':
        return cls(
            node_id=data['node_id'],
            range_start=data['range_start'],
            range_end=data['range_end'],
            content=data['content'],
            children=data.get('children', []),
            depth=data.get('depth', 0),
            last_updated=data.get('last_updated', 0)
        )


class SimpleMemory:
    """
    Simple Memory layer - fast-decay view of complete history.
    - Updated every 16 beats (fixed constraint)
    - Uses speed model for compression
    - Provides fast-decay global context
    """

    BRANCH_FACTOR = 16
    UPDATE_PERIOD = 16  # Fixed constraint per architecture

    def __init__(self, storage_path: Path, llm_client=None, log_callback: Optional[Callable[[str, dict], None]] = None):
        self.storage_path = storage_path
        self.tree_file = storage_path / 'simple_memory_tree.json'
        self.nodes: dict[str, SimpleMemoryNode] = {}
        self.metadata: dict = {}
        self.compression_engine = CompressionEngine(
            FastDecayRule(),
            llm_client=llm_client,
            log_callback=log_callback,
            model_name="speed-model"
        )
        self._loaded = False
        self._log_callback = log_callback

    def load(self) -> None:
        """Load the Simple Memory tree from storage."""
        if self.tree_file.exists():
            try:
                with open(self.tree_file, 'r') as f:
                    content = f.read().strip()
                    if content:
                        data = json.loads(content)
                        self.metadata = data.get('metadata', {})
                        self.nodes = {
                            node_id: SimpleMemoryNode.from_dict(node_data)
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
            'compression_rule': 'fast_decay'
        }
        self.nodes = {}

    def save(self) -> None:
        """Save the Simple Memory tree to storage."""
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
        """Get the root node content (fast-decay view of complete history)."""
        if 'root' in self.nodes:
            return self.nodes['root'].content
        return ""

    def get_or_create_leaf(self, beat: int) -> SimpleMemoryNode:
        """Get or create a leaf node for the given beat."""
        leaf_index = HexTreeUtils.get_leaf_index_for_beat(beat)
        node_id = f"leaf_{leaf_index}"

        if node_id in self.nodes:
            return self.nodes[node_id]

        range_start, range_end = HexTreeUtils.get_leaf_range(leaf_index)
        node = SimpleMemoryNode(
            node_id=node_id,
            range_start=range_start,
            range_end=range_end,
            content="",
            children=[],
            depth=0
        )
        self.nodes[node_id] = node
        return node

    def add_perception(self, beat: int, content: str) -> None:
        """Add a perception to the leaf node for this beat."""
        leaf = self.get_or_create_leaf(beat)
        if leaf.content:
            leaf.content += "\n"
        leaf.content += f"[Beat {beat}] {content}"
        leaf.last_updated = beat

    def update_tree(self, current_beat: int) -> None:
        """
        Update the tree from leaf to root.
        This is called every UPDATE_PERIOD beats.
        """
        # Find all leaf nodes that need to be integrated
        leaf_indices = set()
        for node_id, node in self.nodes.items():
            if node_id.startswith('leaf_') and node.content:
                leaf_index = int(node_id.split('_')[1])
                leaf_indices.add(leaf_index)

        if not leaf_indices:
            return

        # Calculate max depth needed
        max_leaf_index = max(leaf_indices)
        max_depth = HexTreeUtils.calculate_depth((max_leaf_index + 1) * self.BRANCH_FACTOR)

        # Build tree from leaves up
        for depth in range(1, max_depth + 1):
            self._compress_level(depth, leaf_indices)

        # Update metadata
        self.metadata['total_beats'] = current_beat
        self.metadata['tree_depth'] = max_depth

    def _compress_level(self, depth: int, leaf_indices: set) -> None:
        """Compress all nodes at a given depth level."""
        # Group leaf indices by their parent at this depth
        parents = {}

        for leaf_index in leaf_indices:
            # Calculate parent index at this depth
            parent_index = leaf_index
            for _ in range(depth):
                parent_index = parent_index // self.BRANCH_FACTOR

            parent_id = HexTreeUtils.generate_node_id(depth, parent_index)

            if parent_id not in parents:
                parents[parent_id] = []
            parents[parent_id].append(leaf_index)

        # Compress each parent
        for parent_id, child_leaf_indices in parents.items():
            # Get child nodes (could be leaves or intermediate nodes)
            child_nodes = []
            for leaf_index in sorted(child_leaf_indices)[:self.BRANCH_FACTOR]:
                if depth == 1:
                    # Children are leaf nodes
                    node_id = f"leaf_{leaf_index}"
                else:
                    # Children are intermediate nodes
                    child_index = leaf_index
                    for _ in range(depth - 1):
                        child_index = child_index // self.BRANCH_FACTOR
                    node_id = HexTreeUtils.generate_node_id(depth - 1, child_index)

                if node_id in self.nodes:
                    child_nodes.append(self.nodes[node_id])

            if len(child_nodes) >= 2:  # Only compress if we have enough children
                # Compress children
                compressed_content = self.compression_engine.compress_nodes(child_nodes)

                # Calculate range
                range_start = min(n.range_start for n in child_nodes)
                range_end = max(n.range_end for n in child_nodes)

                # Create or update parent node
                parent_node = SimpleMemoryNode(
                    node_id=parent_id,
                    range_start=range_start,
                    range_end=range_end,
                    content=compressed_content,
                    children=[n.node_id for n in child_nodes],
                    depth=depth
                )
                self.nodes[parent_id] = parent_node

        # Update root reference
        if parents:
            # The highest parent becomes root
            max_parent_depth = max(
                int(pid.split('_')[1][1:])  # Extract depth from node_d{X}_i{Y}
                for pid in parents.keys()
            )
            max_parent_index = max(
                int(pid.split('_')[2][1:])
                for pid in parents.keys()
                if int(pid.split('_')[1][1:]) == max_parent_depth
            )
            root_id = HexTreeUtils.generate_node_id(max_parent_depth, max_parent_index)

            if root_id in self.nodes:
                # Rename to root
                root_node = self.nodes.pop(root_id)
                root_node.node_id = 'root'
                self.nodes['root'] = root_node

    async def update_tree_async(self, current_beat: int) -> list[CompressionResult]:
        """
        Update the tree asynchronously using LLM compression.
        Returns list of compression results for logging.
        """
        results = []

        # Find all leaf nodes that need to be integrated
        leaf_indices = set()
        for node_id, node in self.nodes.items():
            if node_id.startswith('leaf_') and node.content:
                leaf_index = int(node_id.split('_')[1])
                leaf_indices.add(leaf_index)

        if not leaf_indices:
            return results

        # Calculate max depth needed
        max_leaf_index = max(leaf_indices)
        max_depth = HexTreeUtils.calculate_depth((max_leaf_index + 1) * self.BRANCH_FACTOR)

        # Build tree from leaves up
        for depth in range(1, max_depth + 1):
            depth_results = await self._compress_level_async(depth, leaf_indices)
            results.extend(depth_results)

        # Update metadata
        self.metadata['total_beats'] = current_beat
        self.metadata['tree_depth'] = max_depth

        return results

    async def _compress_level_async(self, depth: int, leaf_indices: set) -> list[CompressionResult]:
        """Compress all nodes at a given depth level asynchronously."""
        results = []

        # Group leaf indices by their parent at this depth
        parents = {}

        for leaf_index in leaf_indices:
            # Calculate parent index at this depth
            parent_index = leaf_index
            for _ in range(depth):
                parent_index = parent_index // self.BRANCH_FACTOR

            parent_id = HexTreeUtils.generate_node_id(depth, parent_index)

            if parent_id not in parents:
                parents[parent_id] = []
            parents[parent_id].append(leaf_index)

        # Compress each parent
        for parent_id, child_leaf_indices in parents.items():
            # Get child nodes (could be leaves or intermediate nodes)
            child_nodes = []
            for leaf_index in sorted(child_leaf_indices)[:self.BRANCH_FACTOR]:
                if depth == 1:
                    # Children are leaf nodes
                    node_id = f"leaf_{leaf_index}"
                else:
                    # Children are intermediate nodes
                    child_index = leaf_index
                    for _ in range(depth - 1):
                        child_index = child_index // self.BRANCH_FACTOR
                    node_id = HexTreeUtils.generate_node_id(depth - 1, child_index)

                if node_id in self.nodes:
                    child_nodes.append(self.nodes[node_id])

            if len(child_nodes) >= 2:  # Only compress if we have enough children
                # Compress children using async method with LLM logging
                result = await self.compression_engine.compress_nodes_async(child_nodes)
                results.append(result)

                # Calculate range
                range_start = min(n.range_start for n in child_nodes)
                range_end = max(n.range_end for n in child_nodes)

                # Create or update parent node
                parent_node = SimpleMemoryNode(
                    node_id=parent_id,
                    range_start=range_start,
                    range_end=range_end,
                    content=result.content,
                    children=[n.node_id for n in child_nodes],
                    depth=depth
                )
                self.nodes[parent_id] = parent_node

        # Update root reference
        if parents:
            # The highest parent becomes root
            max_parent_depth = max(
                int(pid.split('_')[1][1:])  # Extract depth from node_d{X}_i{Y}
                for pid in parents.keys()
            )
            max_parent_index = max(
                int(pid.split('_')[2][1:])
                for pid in parents.keys()
                if int(pid.split('_')[1][1:]) == max_parent_depth
            )
            root_id = HexTreeUtils.generate_node_id(max_parent_depth, max_parent_index)

            if root_id in self.nodes:
                # Rename to root
                root_node = self.nodes.pop(root_id)
                root_node.node_id = 'root'
                self.nodes['root'] = root_node

        return results

    def should_update(self, current_beat: int) -> bool:
        """Check if Simple Memory should be updated at this beat."""
        return current_beat > 0 and current_beat % self.UPDATE_PERIOD == 0

    def get_path_to_beat(self, target_beat: int) -> list[SimpleMemoryNode]:
        """
        Navigate from root to the leaf containing target_beat.
        Returns the path of nodes from root to leaf.
        """
        if 'root' not in self.nodes:
            return []

        leaf_index = HexTreeUtils.get_leaf_index_for_beat(target_beat)
        max_depth = self.metadata.get('tree_depth', 1)

        path = []
        current_id = 'root'

        if current_id in self.nodes:
            path.append(self.nodes[current_id])

        # Navigate down
        for depth in range(max_depth - 1, 0, -1):
            parent_index = leaf_index
            for _ in range(depth):
                parent_index = parent_index // self.BRANCH_FACTOR

            node_id = HexTreeUtils.generate_node_id(depth, parent_index)

            if node_id in self.nodes:
                path.append(self.nodes[node_id])
            else:
                break

        # Add leaf
        leaf_id = f"leaf_{leaf_index}"
        if leaf_id in self.nodes:
            path.append(self.nodes[leaf_id])

        return path
