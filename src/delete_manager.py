"""Safe deletion manager — moves files to trash with undo support."""

from __future__ import annotations

import os
import shutil
import time
from datetime import datetime
from pathlib import Path

DEFAULT_TRASH_DIR = "/Volumes/T9/.DuplicateFinderTrash"
LOG_FILE = "deletion_log.txt"


class DeleteManager:
    """Manages safe file deletion with trash folder and logging."""

    def __init__(self, trash_dir: str = DEFAULT_TRASH_DIR):
        self.trash_dir = Path(trash_dir)
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.trash_dir / LOG_FILE
        self._last_batch: list[tuple[str, str]] = []  # (original, trash_path)

    def move_to_trash(self, file_paths: list[str]) -> tuple[int, int, list[str]]:
        """
        Move files to trash directory, preserving relative paths.
        
        Returns: (files_moved, bytes_freed, errors)
        """
        moved = 0
        bytes_freed = 0
        errors: list[str] = []
        self._last_batch = []
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        for file_path in file_paths:
            try:
                src = Path(file_path)
                if not src.exists():
                    errors.append(f"Not found: {file_path}")
                    continue

                file_size = src.stat().st_size

                # Create a unique trash path preserving original name
                # Format: trash_dir/timestamp/relative_path
                batch_dir = self.trash_dir / timestamp
                # Use hash of path to create unique subdir
                rel = src.name
                dest = batch_dir / rel
                
                # Handle name collisions
                counter = 1
                while dest.exists():
                    stem = src.stem
                    ext = src.suffix
                    dest = batch_dir / f"{stem}_{counter}{ext}"
                    counter += 1

                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))

                self._last_batch.append((file_path, str(dest)))
                moved += 1
                bytes_freed += file_size

                # Log the operation
                self._log(f"MOVED: {file_path} -> {dest}")

            except Exception as e:
                errors.append(f"Error moving {file_path}: {e}")

        return moved, bytes_freed, errors

    def undo_last_batch(self) -> tuple[int, list[str]]:
        """
        Restore the last batch of deleted files.
        
        Returns: (files_restored, errors)
        """
        restored = 0
        errors: list[str] = []

        for original_path, trash_path in reversed(self._last_batch):
            try:
                src = Path(trash_path)
                dest = Path(original_path)

                if not src.exists():
                    errors.append(f"Trash file not found: {trash_path}")
                    continue

                if dest.exists():
                    errors.append(f"Original location occupied: {original_path}")
                    continue

                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                restored += 1
                self._log(f"RESTORED: {trash_path} -> {original_path}")

            except Exception as e:
                errors.append(f"Error restoring {original_path}: {e}")

        self._last_batch = []
        return restored, errors

    def get_trash_size(self) -> int:
        """Get total size of files in trash in bytes."""
        total = 0
        if self.trash_dir.exists():
            for f in self.trash_dir.rglob("*"):
                if f.is_file() and f.name != LOG_FILE:
                    try:
                        total += f.stat().st_size
                    except OSError:
                        pass
        return total

    def empty_trash(self) -> tuple[int, int]:
        """
        Permanently delete all files in trash.
        
        Returns: (files_deleted, bytes_freed)
        """
        files_deleted = 0
        bytes_freed = 0

        if self.trash_dir.exists():
            for f in self.trash_dir.rglob("*"):
                if f.is_file() and f.name != LOG_FILE:
                    try:
                        bytes_freed += f.stat().st_size
                        f.unlink()
                        files_deleted += 1
                    except OSError:
                        pass

            # Clean up empty directories
            for d in sorted(self.trash_dir.rglob("*"), reverse=True):
                if d.is_dir():
                    try:
                        d.rmdir()
                    except OSError:
                        pass

        self._log(f"EMPTIED TRASH: {files_deleted} files, {bytes_freed} bytes")
        return files_deleted, bytes_freed

    def _log(self, message: str) -> None:
        """Append a log entry."""
        timestamp = datetime.now().isoformat()
        with open(self.log_path, "a") as f:
            f.write(f"[{timestamp}] {message}\n")
