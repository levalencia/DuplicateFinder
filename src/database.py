"""Database manager for persistent caching of scan results."""

from __future__ import annotations

import sqlite3
import json
import time
from pathlib import Path
from typing import Any

import numpy as np


class DatabaseManager:
    """
    Manages a SQLite database to cache expensive scan results
    (fingerprints, hashes, embeddings) keyed by file path and mtime.
    """

    def __init__(self, db_path: str = "cache.db"):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self):
        """Get connection with a longer timeout for external drives."""
        conn = sqlite3.connect(self.db_path, timeout=20.0)
        # Enable WAL (Write-Ahead Logging) for better concurrency
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self):
        """Initialize the database schema."""
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS file_cache (
                    path TEXT PRIMARY KEY,
                    mtime REAL NOT NULL,
                    size INTEGER NOT NULL,
                    
                    -- Audio Data
                    audio_fingerprint TEXT,
                    audio_duration REAL,
                    
                    -- Image Data
                    image_phash TEXT,
                    image_clip_embedding BLOB,
                    
                    last_updated REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_mtime ON file_cache(mtime)")
            conn.commit()

    def get_cached_audio_fingerprint(self, path: str, mtime: float) -> tuple[str, float] | None:
        """
        Retrieve cached fingerprint if file hasn't changed.
        Returns: (fingerprint, duration) or None
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT audio_fingerprint, audio_duration FROM file_cache WHERE path = ? AND mtime = ?",
                (path, mtime),
            )
            row = cursor.fetchone()
            if row and row[0]:
                return row[0], row[1]
        return None

    def cache_audio_fingerprint(self, path: str, mtime: float, size: int, fingerprint: str, duration: float):
        """Save audio fingerprint."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO file_cache (path, mtime, size, audio_fingerprint, audio_duration, last_updated)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    mtime=excluded.mtime,
                    size=excluded.size,
                    audio_fingerprint=excluded.audio_fingerprint,
                    audio_duration=excluded.audio_duration,
                    last_updated=excluded.last_updated
                """,
                (path, mtime, size, fingerprint, duration, time.time()),
            )
            conn.commit()

    def get_cached_image_phash(self, path: str, mtime: float) -> str | None:
        """Retrieve cached pHash."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT image_phash FROM file_cache WHERE path = ? AND mtime = ?",
                (path, mtime),
            )
            row = cursor.fetchone()
            if row and row[0]:
                return row[0]
        return None

    def cache_image_phash(self, path: str, mtime: float, size: int, phash: str):
        """Save image pHash."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO file_cache (path, mtime, size, image_phash, last_updated)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    mtime=excluded.mtime,
                    size=excluded.size,
                    image_phash=excluded.image_phash,
                    last_updated=excluded.last_updated
                """,
                (path, mtime, size, phash, time.time()),
            )
            conn.commit()

    def get_cached_image_embedding(self, path: str, mtime: float) -> np.ndarray | None:
        """Retrieve cached CLIP embedding."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT image_clip_embedding FROM file_cache WHERE path = ? AND mtime = ?",
                (path, mtime),
            )
            row = cursor.fetchone()
            if row and row[0]:
                return np.frombuffer(row[0], dtype=np.float32)
        return None

    def cache_image_embedding(self, path: str, mtime: float, size: int, embedding: np.ndarray):
        """Save CLIP embedding."""
        # Ensure embedding is float32 regular bytes
        embedding_bytes = embedding.astype(np.float32).tobytes()
        
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO file_cache (path, mtime, size, image_clip_embedding, last_updated)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    mtime=excluded.mtime,
                    size=excluded.size,
                    image_clip_embedding=excluded.image_clip_embedding,
                    last_updated=excluded.last_updated
                """,
                (path, mtime, size, embedding_bytes, time.time()),
            )
            conn.commit()

    def clear_cache_for_paths(self, root_dirs: list[str]):
        """
        Delete all cached entries for files within the specified root directories.
        Used for 'Force Rescan'.
        """
        with self._get_connection() as conn:
            for root in root_dirs:
                # Use LIKE with escape if needed, but here simple path prefix works
                # Or use glob-like pattern. SQLite || is concatenate.
                conn.execute("DELETE FROM file_cache WHERE path LIKE ?", (root + "%",))
            conn.commit()

    def get_known_phash_map(self, paths: list[str]) -> dict[str, str]:
        """Bulk retrieve pHashes for a list of paths if mtime matches."""
        # This is an optimization for batch processing
        # Note: In a real heavy implementation, we might filter by mtime in python or 
        # pass tuples to DB. For simplicity, we just look up by path and verify mtime in caller 
        # OR we assume caller asks one by one.
        # Let's simple: currently optimized for single file lookups or caller loops.
        pass
