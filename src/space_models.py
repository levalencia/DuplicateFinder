"""Models for space analysis (large files and folders)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from src.models import FileInfo

@dataclass
class LargeFolder:
    """Represents a folder with its total size including subdirectories."""
    path: str
    name: str
    total_size: int
    file_count: int
    is_leaf: bool = False

@dataclass
class SpaceAnalysisResult:
    """Result of a space analysis scan."""
    scan_id: str
    timestamp: float = field(default_factory=time.time)
    root_dirs: list[str] = field(default_factory=list)
    top_files: list[FileInfo] = field(default_factory=list)
    top_folders: list[LargeFolder] = field(default_factory=list)
    scan_duration_seconds: float = 0.0
