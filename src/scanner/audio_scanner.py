"""Audio duplicate scanner — supports name+size and chromaprint fingerprinting."""

from __future__ import annotations

import time
import uuid
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed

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
    Scan directories for duplicate audio files (Name + Size strategy).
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
            group_files.sort(key=lambda f: f.path)
            duplicate_groups.append(
                DuplicateGroup(
                    group_id=f"audio_{stem}_{size}",
                    files=group_files,
                    strategy=ScanStrategy.NAME_SIZE,
                    similarity_score=1.0,
                )
            )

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


# ---------------------------------------------------------------------------
# Fingerprint Scanning
# ---------------------------------------------------------------------------

def _compute_fingerprint(file_path: str) -> tuple[str, str | None, float, str | None]:
    """
    Compute chromaprint fingerprint for a single file.
    Returns: (file_path, fingerprint_str, duration, error)
    """
    try:
        import acoustid
        # acoustid.fingerprint_file returns (duration, fingerprint_bytes)
        # We need the hex string for easy comparison/hashing
        duration, fp_bytes = acoustid.fingerprint_file(file_path)
        return (file_path, fp_bytes.decode('ascii'), duration, None)
    except Exception as e:
        return (file_path, None, 0.0, str(e))


def scan_audio_duplicates_fingerprint(
    root_dirs: list[str],
    max_workers: int = 4,
    progress_callback: callable | None = None,
) -> ScanResult:
    """
    Scan for audio duplicates using Chromaprint fingerprints.
    Robust to metadata/filename differences.
    """
    start = time.time()
    scan_id = str(uuid.uuid4())[:8]

    if progress_callback:
        progress_callback("Scanning for audio files...")

    files: list[FileInfo] = list(walk_files(root_dirs, FileType.AUDIO))
    
    if progress_callback:
        progress_callback(f"Found {len(files):,} files. Computing fingerprints...")

    from src.database import DatabaseManager
    db = DatabaseManager()

    path_to_file = {f.path: f for f in files}
    fingerprint_map = defaultdict(list)
    errors = []
    completed = 0
    
    files_to_process = []
    
    # Check cache first
    for f in files:
        cached = db.get_cached_audio_fingerprint(f.path, f.mtime)
        if cached:
            fp, duration = cached
            key = (round(duration), fp)
            fingerprint_map[key].append(f.path)
            completed += 1
        else:
            files_to_process.append(f)
            
    if progress_callback:
        progress_callback(f"Found {len(files):,} files. {len(files) - len(files_to_process):,} cached. Processing {len(files_to_process):,}...")

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_compute_fingerprint, f.path): f for f in files_to_process}
        
        for future in as_completed(futures):
            path, fp, duration, err = future.result()
            completed += 1
            f_info = path_to_file[path]
            
            if err:
                errors.append(f"{path}: {err}")
            elif fp:
                # Cache result
                db.cache_audio_fingerprint(path, f_info.mtime, f_info.size, fp, duration)
                
                key = (round(duration), fp)
                fingerprint_map[key].append(path)

            if progress_callback and completed % 50 == 0:
                progress_callback(f"Processed {completed:,} / {len(files):,} files...")

            if progress_callback and completed % 100 == 0:
                progress_callback(f"Fingerprinted {completed:,} / {len(files):,} files...")

    # Build groups
    duplicate_groups = []
    
    for (dur, fp), paths in fingerprint_map.items():
        if len(paths) >= 2:
            group_files = [path_to_file[p] for p in paths if p in path_to_file]
            if len(group_files) < 2:
                continue
                
            import hashlib
            fp_id = hashlib.sha1(fp.encode()).hexdigest()[:16]
            
            duplicate_groups.append(
                DuplicateGroup(
                    group_id=f"fp_{fp_id}",
                    files=group_files,
                    strategy=ScanStrategy.FINGERPRINT,
                    similarity_score=1.0,
                )
            )

    duplicate_groups.sort(key=lambda g: g.saveable_size, reverse=True)
    elapsed = time.time() - start

    result = ScanResult(
        scan_id=scan_id,
        root_dirs=root_dirs,
        file_type=FileType.AUDIO,
        groups=duplicate_groups,
        total_files_scanned=len(files),
        scan_duration_seconds=elapsed,
        errors=errors,
    )
    result.compute_stats()

    if progress_callback:
        progress_callback(
            f"Fingerprint scan done! {result.total_duplicates:,} duplicates in "
            f"{len(duplicate_groups):,} groups ({elapsed:.1f}s)."
        )

    return result
