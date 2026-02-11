"""Scanner for identifying largest files and folders."""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path
from collections import defaultdict

from src.models import FileInfo, FileType
from src.space_models import LargeFolder, SpaceAnalysisResult
from src.scanner.file_walker import SKIP_DIRS

def scan_space_usage(
    root_dirs: list[str],
    top_files_count: int = 100,
    top_folders_count: int = 20,
    progress_callback: callable | None = None,
) -> SpaceAnalysisResult:
    """
    Scan directories for largest files and folders.
    'Deepest level' folders are prioritized.
    """
    start_time = time.time()
    scan_id = str(uuid.uuid4())[:8]

    all_files: list[FileInfo] = []
    # folder_path -> {direct_size, total_size, file_count, children_paths}
    folder_stats = defaultdict(lambda: {"direct_size": 0, "total_size": 0, "file_count": 0, "children": set()})

    for root_dir in root_dirs:
        if progress_callback:
            progress_callback(f"Analyzing {root_dir}...")
            
        for root, dirs, files in os.walk(root_dir):
            # Skip blacklisted directories
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            
            current_folder = root
            
            # Process files in current directory
            for f in files:
                if f.startswith(".") or f.startswith("._"):
                    continue
                    
                file_path = os.path.join(root, f)
                try:
                    stat = os.stat(file_path)
                    size = stat.st_size
                    
                    # Store file info
                    fi = FileInfo(
                        path=file_path,
                        name=f,
                        stem=os.path.splitext(f)[0],
                        size=size,
                        mtime=stat.st_mtime,
                        file_type=FileType.AUDIO if f.lower().endswith(('.mp3', '.wav', '.flac', '.m4a', '.m4p')) else FileType.IMAGE, # Approximate for space analyzer
                        extension=os.path.splitext(f)[1].lower()
                    )
                    all_files.append(fi)
                    
                    # Update folder direct stats
                    folder_stats[current_folder]["direct_size"] += size
                    folder_stats[current_folder]["file_count"] += 1
                except (OSError, PermissionError):
                    continue

            # Identify children for parent propagation
            for d in dirs:
                child_path = os.path.join(root, d)
                folder_stats[current_folder]["children"].add(child_path)

    if progress_callback:
        progress_callback("Calculating total folder sizes...")

    # Calculate total sizes recursively (bottom-up would be better, but we can just sum up)
    # A simple way to do bottom-up is to sort paths by length descending
    all_paths = sorted(folder_stats.keys(), key=len, reverse=True)
    for path in all_paths:
        total = folder_stats[path]["direct_size"]
        for child in folder_stats[path]["children"]:
            total += folder_stats[child]["total_size"]
        folder_stats[path]["total_size"] = total

    if progress_callback:
        progress_callback("Sorting and filtering results...")

    # 1. Get Top 100 Largest Files
    all_files.sort(key=lambda x: x.size, reverse=True)
    top_files = all_files[:top_files_count]

    # 2. Get Top 20 Largest Folders at "Deepest Level"
    # Heuristic: A folder is 'deepest' if none of its subdirectories are significantly large 
    # OR we just pick all folders and then filter them so no parent-child pair exists in result.
    
    candidates = []
    for path, stats in folder_stats.items():
        candidates.append(LargeFolder(
            path=path,
            name=os.path.basename(path) or path,
            total_size=stats["total_size"],
            file_count=stats["file_count"]
        ))
    
    # Sort candidates by size
    candidates.sort(key=lambda x: x.total_size, reverse=True)
    
    # Filter to get 'deepest' large folders:
    # If a folder A and its subfolder B are both large, we prefer B if B represents a large chunk of A.
    # Actually, a simpler way to satisfy "deepest level" is:
    # Take the top list by size. For any folder in the list, if it has a child also in the top list, 
    # we discard the parent (because the child is "deeper" and also large).
    
    final_folders = []
    top_pool = candidates[:top_folders_count * 5] # Look at more candidates to fill the top 20 after filtering
    
    # Sort top_pool by size descending
    top_pool.sort(key=lambda x: x.total_size, reverse=True)
    
    # Filter out containers: If a subfolder accounts for > 80% of parent's size,
    # the parent is likely just a container and we prefer the more specific child.
    to_skip = set()
    for i, p1 in enumerate(top_pool):
        for j, p2 in enumerate(top_pool):
            if i == j: continue
            if p2.path.startswith(p1.path + os.sep):
                # If child p2 is > 80% of parent p1, skip p1 (container)
                if p2.total_size > (p1.total_size * 0.8):
                    to_skip.add(p1.path)
                    break
    
    filtered = [f for f in top_pool if f.path not in to_skip]
    final_folders = filtered[:top_folders_count]

    elapsed = time.time() - start_time
    return SpaceAnalysisResult(
        scan_id=scan_id,
        root_dirs=root_dirs,
        top_files=top_files,
        top_folders=final_folders,
        scan_duration_seconds=elapsed
    )
