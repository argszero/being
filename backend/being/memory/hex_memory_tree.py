"""HexMemoryTree - Generic 16-ary tree memory implementation using folder structure.

This module provides a generic 16-ary tree implementation for memory layers.
Each memory layer (Simple, Complex, Eternal) uses the same tree structure,
only differing in:
1. Compression prompt (decay rule)
2. Update frequency (16 beats, 256 beats, LLM-triggered)

Storage Structure:
    memory/{layer}/
    ├── metadata.json              # Tree metadata
    └── nodes/                     # Tree nodes
        ├── 0/                     # First child of root (beats 1-16)
        │   ├── metadata.json      # {range: [1,16], content: "...", is_leaf: false}
        │   └── 0/                 # First child of node 0 (beat 1)
        │       ├── metadata.json  # {range: [1,1], is_leaf: true, beat: 1}
        │       └── compressed     # Empty marker file
        ├── 1/                     # Second child of root (beats 17-32)
        └── ...

Leaf Node Metadata (reference to perception_history):
    {
        "range_start": 1,
        "range_end": 1,
        "is_leaf": true,
        "beat": 1,                 # Reference to perception_history/beat_0001
        "last_updated": 123        # Beat when leaf was last updated
    }

Non-Leaf Node Metadata (compressed content):
    {
        "range_start": 1,
        "range_end": 16,
        "is_leaf": false,
        "content": "Compressed summary of children...",
        "children": ["0", "1", ..., "15"],  # Child node indices
        "last_updated": 256        # Beat when node was last compressed
    }
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, Callable, List, Dict, Any

from .compression import CompressionEngine, CompressionResult


@dataclass
class TreeNode:
    """A node in the hex tree."""
    node_path: str  # Path like "0/1/2" from root
    range_start: int
    range_end: int
    is_leaf: bool
    content: str = ""  # For non-leaf: compressed content; for leaf: empty (read from perception_history)
    beat: Optional[int] = None  # For leaf nodes: reference to perception_history beat
    children: List[str] = field(default_factory=list)  # For non-leaf: child node indices
    last_updated: int = 0  # Beat when last updated

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        data = {
            "range_start": self.range_start,
            "range_end": self.range_end,
            "is_leaf": self.is_leaf,
            "last_updated": self.last_updated,
        }
        if self.is_leaf:
            data["beat"] = self.beat
        else:
            data["content"] = self.content
            data["children"] = self.children
        return data

    @classmethod
    def from_dict(cls, node_path: str, data: dict) -> "TreeNode":
        """Create from dictionary."""
        return cls(
            node_path=node_path,
            range_start=data["range_start"],
            range_end=data["range_end"],
            is_leaf=data["is_leaf"],
            content=data.get("content", ""),
            beat=data.get("beat"),
            children=data.get("children", []),
            last_updated=data.get("last_updated", 0),
        )


class HexMemoryTree:
    """
    Generic 16-ary tree memory implementation.

    Each memory layer (Simple, Complex, Eternal) uses this same structure,
    only differing in compression prompt and update frequency.
    """

    BRANCH_FACTOR = 16

    def __init__(
        self,
        storage_path: Path,
        compression_engine: CompressionEngine,
        perception_history_path: Path,  # Path to perception_history folder
    ):
        self.storage_path = storage_path
        self.nodes_path = storage_path / "nodes"
        self.metadata_file = storage_path / "metadata.json"
        self.compression_engine = compression_engine
        self.perception_history_path = perception_history_path

        # Ensure directories exist
        self.nodes_path.mkdir(parents=True, exist_ok=True)

        # Load or initialize metadata
        self.metadata = self._load_metadata()

    def load(self) -> None:
        """Load the tree from storage.

        This method is called during activation to ensure metadata is loaded.
        The tree structure itself is loaded on-demand from filesystem.
        """
        self.metadata = self._load_metadata()

    def save(self) -> None:
        """Save the tree metadata to storage.

        Note: Individual nodes are saved when created/modified.
        This method only saves the tree-level metadata.
        """
        self._save_metadata()

    def _load_metadata(self) -> dict:
        """Load tree metadata from file."""
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {
            "branch_factor": self.BRANCH_FACTOR,
            "total_beats": 0,
            "max_depth": 0,
        }

    def _save_metadata(self) -> None:
        """Save tree metadata to file."""
        with open(self.metadata_file, "w") as f:
            json.dump(self.metadata, f, indent=2)

    def _get_node_path(self, node_path: str) -> Path:
        """Get filesystem path for a node."""
        return self.nodes_path / node_path.replace("/", "/")

    def _load_node(self, node_path: str) -> Optional[TreeNode]:
        """Load a node from filesystem."""
        metadata_path = self._get_node_path(node_path) / "metadata.json"
        if not metadata_path.exists():
            return None
        try:
            with open(metadata_path, "r") as f:
                data = json.load(f)
            return TreeNode.from_dict(node_path, data)
        except (json.JSONDecodeError, IOError):
            return None

    def _save_node(self, node: TreeNode) -> None:
        """Save a node to filesystem."""
        node_dir = self._get_node_path(node.node_path)
        node_dir.mkdir(parents=True, exist_ok=True)

        metadata_path = node_dir / "metadata.json"
        with open(metadata_path, "w") as f:
            json.dump(node.to_dict(), f, indent=2)

    def _get_leaf_node_path(self, beat: int) -> str:
        """
        Calculate the node path for a beat's leaf node in a 16-ary tree.

        The tree grows dynamically:
        - Beats 1-16:    depth 2, paths "0/0" to "0/15"
        - Beats 17-32:   depth 2, paths "1/0" to "1/15"
        - Beats 257-272: depth 3, paths "0/0/0" to "0/0/15"
        - etc.

        Beat 1 -> "0/0"
        Beat 3 -> "0/2"
        Beat 16 -> "0/15"
        Beat 17 -> "1/0"
        Beat 257 -> "0/0/0"
        """
        # 0-indexed leaf index
        leaf_index = beat - 1

        # Calculate path components by converting to base-16
        # Each digit represents one level in the tree
        path_components = []
        remaining = leaf_index

        while remaining > 0:
            path_components.insert(0, str(remaining % self.BRANCH_FACTOR))
            remaining //= self.BRANCH_FACTOR

        # Ensure at least 2 levels (root's children are at level 1)
        # For beats 1-16, we need paths like "0/0" through "0/15"
        # This means we need at least 2 components
        while len(path_components) < 2:
            path_components.insert(0, "0")

        return "/".join(path_components)

    def _get_node_range(self, node_path: str) -> tuple[int, int]:
        """
        Calculate the beat range for a node path in a 16-ary tree.

        For a path like "0/2":
        - "0" means first group of 16 beats (beats 1-256 at level 1)
        - "2" means third beat within that group
        - Result: beat 3

        For a path like "1/0":
        - "1" means second group of 16 beats
        - "0" means first beat within that group
        - Result: beat 17
        """
        if not node_path:
            return (1, float("inf"))

        components = node_path.split("/")

        # Calculate how many beats each component at each level represents
        # Level 0 (root's children): each represents 16 beats
        # Level 1: each represents 1 beat (leaf)
        # If tree grows deeper, level 2 would also be leaves

        # For now, leaves are always at the last level
        # The number of beats per component at level i

        depth = len(components)
        beats_per_leaf = 1

        # Calculate the range
        # Start with 0-indexed position
        position = 0
        for i, comp in enumerate(components):
            idx = int(comp)
            # At level i, each index spans 16^(depth - i - 1) beats
            span_at_level = self.BRANCH_FACTOR ** (depth - i - 1)
            position += idx * span_at_level

        # Convert to 1-indexed beat number
        start_beat = position + 1
        end_beat = position + beats_per_leaf

        return (start_beat, end_beat)

    def get_or_create_leaf(self, beat: int) -> TreeNode:
        """Get or create a leaf node for the given beat."""
        import logging
        logger = logging.getLogger(__name__)

        node_path = self._get_leaf_node_path(beat)
        logger.info(f"[get_or_create_leaf] Beat {beat} -> path '{node_path}'")

        # Try to load existing node
        node = self._load_node(node_path)
        if node is not None:
            logger.info(f"[get_or_create_leaf] Found existing node at '{node_path}'")
            return node

        # Create new leaf node
        logger.info(f"[get_or_create_leaf] Creating new leaf node at '{node_path}'")
        range_start, range_end = self._get_node_range(node_path)
        node = TreeNode(
            node_path=node_path,
            range_start=range_start,
            range_end=range_end,
            is_leaf=True,
            beat=beat,
        )
        self._save_node(node)
        logger.info(f"[get_or_create_leaf] Saved new node to '{node_path}'")

        # Update metadata
        self.metadata["total_beats"] = max(self.metadata["total_beats"], beat)
        depth = len(node_path.split("/"))
        self.metadata["max_depth"] = max(self.metadata["max_depth"], depth)
        self._save_metadata()

        return node

    def _get_beat_content(self, beat: int) -> str:
        """Get content for a beat from perception_history."""
        import logging
        logger = logging.getLogger(__name__)

        beat_folder = self.perception_history_path / f"beat_{beat:04d}"
        perceptions_file = beat_folder / "perceptions.jsonl"

        logger.debug(f"[_get_beat_content] Looking for beat {beat} at: {perceptions_file}")

        if not perceptions_file.exists():
            logger.debug(f"[_get_beat_content] File not found: {perceptions_file}")
            return ""

        contents = []
        try:
            with open(perceptions_file, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        # Format: [Beat X] Type from Source: Content
                        content = data.get("content", "")
                        if isinstance(content, dict):
                            content = content.get("content", str(content))
                        entry = f"[Beat {data.get('beat', beat)}] {data.get('type', 'unknown')} from {data.get('source', 'unknown')}: {content}"
                        contents.append(entry)
                    except json.JSONDecodeError:
                        continue
        except IOError as e:
            logger.warning(f"[_get_beat_content] Error reading file: {e}")
            pass

        result = "\n".join(contents)
        logger.debug(f"[_get_beat_content] Beat {beat}: found {len(contents)} entries, {len(result)} chars")
        return result

    def get_node_content(self, node: TreeNode) -> str:
        """Get content for a node (leaf reads from perception_history, non-leaf returns stored content)."""
        if node.is_leaf:
            if node.beat is not None:
                return self._get_beat_content(node.beat)
            return ""
        return node.content

    def get_root_content(self) -> str:
        """Get the root node's compressed content.

        If no compressed nodes exist yet (not enough beats for compression),
        dynamically collect content from all leaf nodes.
        """
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[HexMemoryTree] Getting root content from {self.storage_path}")

        # Find root node (highest level node with content)
        root_candidates = []
        metadata_files = list(self.nodes_path.rglob("metadata.json"))
        logger.info(f"[HexMemoryTree] Found {len(metadata_files)} metadata files")

        for node_dir in metadata_files:
            rel_path = node_dir.parent.relative_to(self.nodes_path)
            node_path = str(rel_path).replace("\\", "/")
            logger.debug(f"[HexMemoryTree] Checking node: {node_path}")
            node = self._load_node(node_path)
            if node and not node.is_leaf and node.content:
                depth = len(node_path.split("/"))
                root_candidates.append((depth, node))
                logger.info(f"[HexMemoryTree] Found root candidate at depth {depth}: {node_path}")

        if root_candidates:
            # Return deepest node with content (most compressed)
            root_candidates.sort(reverse=True)
            content = root_candidates[0][1].content
            logger.info(f"[HexMemoryTree] Returning compressed root content ({len(content)} chars)")
            return content

        # No compressed nodes yet - collect content from all leaf nodes
        logger.info(f"[HexMemoryTree] No compressed nodes found, collecting from leaf nodes...")
        leaf_contents = []
        for node_dir in metadata_files:
            rel_path = node_dir.parent.relative_to(self.nodes_path)
            node_path = str(rel_path).replace("\\", "/")
            node = self._load_node(node_path)
            if node and node.is_leaf and node.beat is not None:
                logger.info(f"[HexMemoryTree] Found leaf node: {node_path} -> beat {node.beat}")
                content = self._get_beat_content(node.beat)
                logger.info(f"[HexMemoryTree] Beat {node.beat} content: {content[:100] if content else '(empty)'}")
                if content:
                    leaf_contents.append((node.beat, content))

        if leaf_contents:
            # Sort by beat and join
            leaf_contents.sort()
            result = "\n\n".join([f"[Beats {beat}] {content}" for beat, content in leaf_contents])
            logger.info(f"[HexMemoryTree] Returning content from {len(leaf_contents)} leaf nodes ({len(result)} chars)")
            return result

        logger.warning(f"[HexMemoryTree] No content found in tree")
        return ""

    def find_uncompressed_leaves(self, up_to_beat: int) -> List[TreeNode]:
        """Find all leaf nodes that haven't been compressed yet."""
        uncompressed = []

        for beat in range(1, up_to_beat + 1):
            node_path = self._get_leaf_node_path(beat)
            node_dir = self._get_node_path(node_path)

            # Check if leaf exists
            if not (node_dir / "metadata.json").exists():
                continue

            # Check if compressed marker exists
            if not (node_dir / "compressed").exists():
                node = self._load_node(node_path)
                if node:
                    uncompressed.append(node)

        return uncompressed

    def mark_leaf_compressed(self, node_path: str, compressed_beat: int) -> None:
        """Mark a leaf node as compressed up to a certain beat."""
        node_dir = self._get_node_path(node_path)
        compressed_marker = node_dir / "compressed"

        # Create or update compressed marker
        compressed_marker.touch()

        # Update node's last_updated
        node = self._load_node(node_path)
        if node:
            node.last_updated = compressed_beat
            self._save_node(node)

    async def compress_node(self, node_path: str, current_beat: int) -> Optional[CompressionResult]:
        """
        Compress a non-leaf node by compressing its children.

        Args:
            node_path: Path to the node to compress (e.g., "0" or "0/1")
            current_beat: Current beat number for timestamp

        Returns:
            CompressionResult if compression occurred, None otherwise
        """
        import logging
        logger = logging.getLogger(__name__)

        # Determine memory type from storage path
        memory_type = self.storage_path.name  # 'simple', 'complex', or 'eternal'
        logger.info(f"[compress_node] {memory_type.upper()} Memory compression for node '{node_path}' at beat {current_beat}")

        node_dir = self._get_node_path(node_path)

        # Find all children (must have BRANCH_FACTOR children to compress)
        child_nodes = []
        for i in range(self.BRANCH_FACTOR):
            child_path = f"{node_path}/{i}" if node_path else str(i)
            child = self._load_node(child_path)
            if child:
                # For leaf children, get content from perception_history
                child_content = self.get_node_content(child)
                # Use empty string if no content (beat exists but no perception)
                if not child_content:
                    child_content = f"[Beat {child.beat}: No perception]"
                # Create temporary node with content for compression
                temp_node = TreeNode(
                    node_path=child.node_path,
                    range_start=child.range_start,
                    range_end=child.range_end,
                    is_leaf=child.is_leaf,
                    content=child_content,
                    beat=child.beat,
                )
                child_nodes.append(temp_node)
                content_preview = child_content[:50] + "..." if len(child_content) > 50 else child_content
                logger.info(f"[compress_node]   Child {i}: beat {child.beat}, content: {content_preview}")

        logger.info(f"[compress_node] Found {len(child_nodes)} children (need {self.BRANCH_FACTOR})")

        if len(child_nodes) < self.BRANCH_FACTOR:
            logger.info(f"[compress_node] Not enough children to compress (need {self.BRANCH_FACTOR}, got {len(child_nodes)})")
            return None  # Need all 16 children to compress

        # Compress children
        logger.info(f"[compress_node] Calling compression engine...")
        result = await self.compression_engine.compress_nodes_async(child_nodes)
        logger.info(f"[compress_node] Compression complete, result length: {len(result.content)} chars")

        # Save compressed node
        range_start = min(n.range_start for n in child_nodes)
        range_end = max(n.range_end for n in child_nodes)

        compressed_node = TreeNode(
            node_path=node_path,
            range_start=range_start,
            range_end=range_end,
            is_leaf=False,
            content=result.content,
            children=[n.node_path.split("/")[-1] for n in child_nodes],
            last_updated=current_beat,
        )
        self._save_node(compressed_node)
        logger.info(f"[compress_node] Saved compressed node to '{node_path}'")

        # Mark leaves as compressed
        for child in child_nodes:
            if child.is_leaf:
                self.mark_leaf_compressed(child.node_path, current_beat)

        # Save LLM request/response to file
        await self._save_compression_logs(node_path, memory_type, current_beat, result, child_nodes)

        return result

    async def _save_compression_logs(self, node_path: str, memory_type: str, current_beat: int, result: CompressionResult, child_nodes: List[TreeNode]) -> None:
        """Save compression request and response logs to the compressed node's folder."""
        import logging
        logger = logging.getLogger(__name__)

        if not child_nodes:
            return

        # Save logs to the compressed node's folder in the memory tree
        node_dir = self._get_node_path(node_path)
        if not node_dir.exists():
            logger.warning(f"[_save_compression_logs] Node folder not found: {node_dir}")
            return

        # Save request
        req_file = node_dir / "compress_req.json"
        req_data = {
            "memory_type": memory_type,
            "beat": current_beat,
            "prompt": result.prompt,
            "model": result.model,
            "timestamp": result.timestamp,
            "child_nodes": [
                {
                    "node_path": n.node_path,
                    "beat": n.beat,
                    "range_start": n.range_start,
                    "range_end": n.range_end,
                    "content_preview": n.content[:200] + "..." if len(n.content) > 200 else n.content
                }
                for n in child_nodes
            ]
        }
        try:
            with open(req_file, 'w') as f:
                json.dump(req_data, f, indent=2, ensure_ascii=False)
            logger.info(f"[_save_compression_logs] Saved request to {req_file}")
        except Exception as e:
            logger.error(f"[_save_compression_logs] Failed to save request: {e}")

        # Save response
        res_file = node_dir / "compress_res.json"
        res_data = {
            "memory_type": memory_type,
            "beat": current_beat,
            "content": result.content,
            "response": result.response,
            "model": result.model,
            "timestamp": result.timestamp
        }
        try:
            with open(res_file, 'w') as f:
                json.dump(res_data, f, indent=2, ensure_ascii=False)
            logger.info(f"[_save_compression_logs] Saved response to {res_file}")
        except Exception as e:
            logger.error(f"[_save_compression_logs] Failed to save response: {e}")

        # Save LLM raw request
        if result.llm_request:
            llm_req_file = node_dir / "compress_llm_req.json"
            try:
                with open(llm_req_file, 'w') as f:
                    json.dump(result.llm_request, f, indent=2, ensure_ascii=False)
                logger.info(f"[_save_compression_logs] Saved LLM request to {llm_req_file}")
            except Exception as e:
                logger.error(f"[_save_compression_logs] Failed to save LLM request: {e}")

        # Save LLM raw response
        if result.llm_response_raw is not None:
            llm_res_file = node_dir / "compress_llm_res.json"
            try:
                with open(llm_res_file, 'w') as f:
                    json.dump({"raw_response": result.llm_response_raw}, f, indent=2, ensure_ascii=False)
                logger.info(f"[_save_compression_logs] Saved LLM raw response to {llm_res_file}")
            except Exception as e:
                logger.error(f"[_save_compression_logs] Failed to save LLM raw response: {e}")

    async def update_tree(self, current_beat: int) -> List[CompressionResult]:
        """
        Update the tree by compressing all unprocessed leaves.

        This is called periodically (e.g., every 16 beats for Simple Memory).
        It finds all uncompressed leaves and compresses them up the tree.

        Returns:
            List of CompressionResult for each compression operation
        """
        results = []

        # Find all uncompressed leaves up to current beat
        uncompressed_leaves = self.find_uncompressed_leaves(current_beat)

        if not uncompressed_leaves:
            return results

        # Group leaves by their parent paths for bottom-up compression
        leaves_by_parent: Dict[str, List[TreeNode]] = {}
        for leaf in uncompressed_leaves:
            parent_path = leaf.node_path.rsplit("/", 1)[0] if "/" in leaf.node_path else ""
            if parent_path not in leaves_by_parent:
                leaves_by_parent[parent_path] = []
            leaves_by_parent[parent_path].append(leaf)

        # Compress each parent that has enough children
        for parent_path, leaves in leaves_by_parent.items():
            if len(leaves) >= 2:
                result = await self.compress_node(parent_path, current_beat)
                if result:
                    results.append(result)

        # TODO: Recursively compress higher levels if needed
        # For now, we only compress one level up

        return results

    def get_path_to_beat(self, target_beat: int) -> List[TreeNode]:
        """
        Get the path from root to a specific beat's leaf node.

        Returns:
            List of nodes from root to leaf
        """
        leaf_path = self._get_leaf_node_path(target_beat)
        path = []

        # Build path from root to leaf
        components = []
        for comp in leaf_path.split("/"):
            components.append(comp)
            node_path = "/".join(components)
            node = self._load_node(node_path)
            if node:
                path.append(node)

        return path
