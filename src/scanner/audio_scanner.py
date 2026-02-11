"""Audio duplicate scanner — groups files by (filename_stem, file_size)."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict

from src.models import (
    DuplicateGroup,
    FileInfo,
    FileType,
    ScanResult,
    ScanStrategy,
)
from src.scanner.file_walker import walk_files


def scan_audio_duplicates(
    root_dirs: list[str],
    progress_callback: callable | None = None,
) -> ScanResult:
    """
    Scan directories for duplicate audio files.
    
    Strategy: Two files are duplicates if they have the same
    filename (stem, without extension) AND the same file size.
    This is extremely fast — no file content reading required.
    
    Args:
        root_dirs: Directories to scan.
        progress_callback: Optional callback(status_str) for UI updates.
        
    Returns:
        ScanResult with duplicate groups.
    """
    start = time.time()
    scan_id = str(uuid.uuid4())[:8]

    if progress_callback:
        progress_callback("Scanning for audio files...")

    # Phase 1: Walk all audio files
    files: list[FileInfo] = []
    file_count = 0

    def on_file_found(count: int) -> None:
        nonlocal file_count
        file_count = count
        if progress_callback:
            progress_callback(f"Found {count:,} audio files...")

    for fi in walk_files(root_dirs, FileType.AUDIO, on_file_found):
        files.append(fi)
        file_count += 1

    if progress_callback:
        progress_callback(f"Found {len(files):,} audio files. Grouping duplicates...")

    # Phase 2: Group by (stem_lower, size)
    groups_map: dict[tuple[str, int], list[FileInfo]] = defaultdict(list)
    for fi in files:
        key = (fi.stem.lower(), fi.size)
        groups_map[key].append(fi)

    # Phase 3: Filter to groups with 2+ files (actual duplicates)
    duplicate_groups: list[DuplicateGroup] = []
    for (stem, size), group_files in groups_map.items():
        if len(group_files) >= 2:
            # Sort by path for deterministic ordering
            group_files.sort(key=lambda f: f.path)
            duplicate_groups.append(
                DuplicateGroup(
                    group_id=f"audio_{stem}_{size}",
                    files=group_files,
                    strategy=ScanStrategy.NAME_SIZE,
                    similarity_score=1.0,
                )
            )

    # Sort groups by saveable size (biggest savings first)
    duplicate_groups.sort(key=lambda g: g.saveable_size, reverse=True)

    elapsed = time.time() - start

    result = ScanResult(
        scan_id=scan_id,
        root_dirs=root_dirs,
        file_type=FileType.AUDIO,
        groups=duplicate_groups,
        total_files_scanned=len(files),
        scan_duration_seconds=elapsed,
    )
    result.compute_stats()

    if progress_callback:
        progress_callback(
            f"Done! Found {result.total_duplicates:,} duplicates in "
            f"{len(duplicate_groups):,} groups. Scan took {elapsed:.1f}s."
        )

    return result
