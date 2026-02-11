"""Data models for the duplicate finder application."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class FileType(Enum):
    AUDIO = "audio"
    IMAGE = "image"


class ScanStrategy(Enum):
    NAME_SIZE = "name_size"         # Audio: same filename + same size
    FINGERPRINT = "fingerprint"     # Audio: chromaprint acoustic fingerprint
    PHASH = "phash"                 # Image: perceptual hash
    CLIP = "clip"                   # Image: CLIP embedding similarity


AUDIO_EXTENSIONS = frozenset({
    ".mp3", ".wav", ".flac", ".ogg",
    ".m4a", ".aac", ".m4b", ".alac", ".aiff", ".wma", ".m4p",
})
IMAGE_EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".png", ".heic", ".heif",
    ".webp", ".gif", ".bmp", ".tiff", ".tif",
})


@dataclass
class FileInfo:
    """Represents a single file on disk."""
    path: str
    name: str              # filename with extension
    stem: str              # filename without extension
    size: int              # bytes
    mtime: float           # modification time
    file_type: FileType
    extension: str

    @classmethod
    def from_path(cls, path: Path, file_type: FileType) -> FileInfo:
        stat = path.stat()
        return cls(
            path=str(path),
            name=path.name,
            stem=path.stem,
            size=stat.st_size,
            mtime=stat.st_mtime,
            file_type=file_type,
            extension=path.suffix.lower(),
        )


@dataclass
class DuplicateGroup:
    """A group of files that are duplicates of each other."""
    group_id: str
    files: list[FileInfo]
    strategy: ScanStrategy
    similarity_score: float = 1.0   # 1.0 = identical

    @property
    def total_size(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def saveable_size(self) -> int:
        """Size saved if we keep only one copy."""
        if not self.files:
            return 0
        # Keep the largest (highest quality), delete rest
        sizes = sorted((f.size for f in self.files), reverse=True)
        return sum(sizes[1:])

    @property
    def count(self) -> int:
        return len(self.files)


@dataclass
class ScanResult:
    """Result of a complete scan operation."""
    scan_id: str
    timestamp: float = field(default_factory=time.time)
    root_dirs: list[str] = field(default_factory=list)
    file_type: FileType = FileType.AUDIO
    groups: list[DuplicateGroup] = field(default_factory=list)
    total_files_scanned: int = 0
    total_duplicates: int = 0
    total_saveable_bytes: int = 0
    scan_duration_seconds: float = 0.0
    errors: list[str] = field(default_factory=list)

    def compute_stats(self) -> None:
        """Recompute aggregate stats from groups."""
        self.total_duplicates = sum(g.count - 1 for g in self.groups)
        self.total_saveable_bytes = sum(g.saveable_size for g in self.groups)
