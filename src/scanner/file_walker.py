"""High-performance file walker using os.scandir for speed."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

from src.models import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, FileInfo, FileType

# Directories to always skip
SKIP_DIRS = frozenset({
    ".DS_Store", ".Spotlight-V100", ".Trashes", ".TemporaryItems",
    ".fseventsd", "$RECYCLE.BIN", "System Volume Information",
    ".DuplicateFinderTrash", "__pycache__", ".git", ".venv",
    "@eaDir",  # Synology NAS metadata
})


def walk_files(
    root_dirs: list[str | Path],
    file_type: FileType,
    progress_callback: callable | None = None,
) -> Generator[FileInfo, None, None]:
    """
    Walk directories yielding FileInfo objects for matching files.
    
    Uses os.scandir() for maximum performance — avoids extra stat calls
    since scandir provides size and type info via DirEntry.
    
    Args:
        root_dirs: List of root directories to scan.
        file_type: Whether to look for audio or image files.
        progress_callback: Optional callback(files_found: int) for progress.
    """
    extensions = AUDIO_EXTENSIONS if file_type == FileType.AUDIO else IMAGE_EXTENSIONS
    count = 0

    if count == 0:
        print(f"DEBUG: Active extensions: {extensions}")

    for root in root_dirs:
        root_str = str(root)
        print(f"DEBUG: Scanning root: {root_str}")
        if not os.path.exists(root_str):
            print(f"DEBUG: Root does not exist: {root_str}")
        
        # Test scandir directly
        try:
            with os.scandir(root_str) as it:
                print(f"DEBUG: Root entries count: {len(list(it))}")
        except Exception as e:
            print(f"DEBUG: Root scandir failed: {e}")

        yield from _scan_dir_recursive(root_str, extensions, file_type, count, progress_callback)


def _scan_dir_recursive(
    dir_path: str,
    extensions: frozenset[str],
    file_type: FileType,
    count: int,
    progress_callback: callable | None,
) -> Generator[FileInfo, None, None]:
    """Recursively scan a directory using os.scandir for speed."""
    try:
        with os.scandir(dir_path) as it:
            entries = list(it)
    except PermissionError as e:
        print(f"DEBUG: Permission denied for {dir_path}: {e}")
        return
    except OSError as e:
        print(f"DEBUG: OSError for {dir_path}: {e}")
        return

    dirs_to_recurse: list[str] = []
    # print(f"DEBUG: Scanning dir entries: {len(entries)} in {dir_path}")

    for entry in entries:
        try:
            name = entry.name
            
            # Skip hidden files/dirs and system dirs
            if name.startswith(".") or name.startswith("._") or name in SKIP_DIRS:
                continue

            if entry.is_dir(follow_symlinks=False):
                if name not in SKIP_DIRS:
                    # print(f"DEBUG: Will recurse into: {name}")
                    dirs_to_recurse.append(entry.path)
            elif entry.is_file(follow_symlinks=False):
                ext = os.path.splitext(name)[1].lower()
                # print(f"DEBUG: Check file {name} ext {ext}")
                if ext in extensions:
                    # print(f"DEBUG: Match! {name}")
                    try:
                        stat = entry.stat(follow_symlinks=False)
                        yield FileInfo(
                            path=entry.path,
                            name=name,
                            stem=os.path.splitext(name)[0],
                            size=stat.st_size,
                            mtime=stat.st_mtime,
                            file_type=file_type,
                            extension=ext,
                        )
                        count += 1
                        if progress_callback and count % 1000 == 0:
                            progress_callback(count)
                    except OSError:
                        continue
        except OSError:
            continue

    # Recurse into subdirectories
    for subdir in dirs_to_recurse:
        yield from _scan_dir_recursive(subdir, extensions, file_type, count, progress_callback)
