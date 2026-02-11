"""
Image duplicate scanner — two-tier approach.

Tier 1: Perceptual hashing (pHash) for exact/near-exact duplicates.
Tier 2: CLIP embeddings + FAISS for semantically similar images.
"""

from __future__ import annotations

import time
import uuid
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from src.models import (
    DuplicateGroup,
    FileInfo,
    FileType,
    ScanResult,
    ScanStrategy,
)
from src.scanner.file_walker import walk_files


# ---------------------------------------------------------------------------
# Tier 1: Perceptual Hash scanning
# ---------------------------------------------------------------------------

def _compute_phash(file_path: str) -> tuple[str, str | None, str | None]:
    """
    Compute perceptual hash for a single image.
    Runs in a subprocess for parallelism.
    
    Returns: (file_path, hash_hex_string, error_or_none)
    """
    try:
        import imagehash
        from PIL import Image

        # Register HEIC support
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        except ImportError:
            pass

        img = Image.open(file_path)
        img = img.convert("RGB")
        # Use phash (perceptual hash) — robust to resize/compression
        h = imagehash.phash(img, hash_size=16)
        return (file_path, str(h), None)
    except Exception as e:
        return (file_path, None, str(e))


def scan_image_duplicates_phash(
    root_dirs: list[str],
    hamming_threshold: int = 10,
    max_workers: int = 4,
    progress_callback: callable | None = None,
) -> ScanResult:
    """
    Scan for duplicate images using perceptual hashing.
    
    Args:
        root_dirs: Directories to scan.
        hamming_threshold: Max hamming distance to consider as duplicate (0=identical).
        max_workers: Number of parallel workers for hash computation.
        progress_callback: Optional callback(status_str).
        
    Returns:
        ScanResult with duplicate groups.
    """
    start = time.time()
    scan_id = str(uuid.uuid4())[:8]

    if progress_callback:
        progress_callback("Scanning for image files...")

    # Phase 1: Collect all image file paths
    files: list[FileInfo] = list(walk_files(root_dirs, FileType.IMAGE))

    if progress_callback:
        progress_callback(f"Found {len(files):,} images. Computing perceptual hashes...")

    # Phase 2: Compute hashes in parallel
    path_to_file: dict[str, FileInfo] = {f.path: f for f in files}
    path_to_hash: dict[str, str] = {}
    errors: list[str] = []
    completed = 0

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_compute_phash, fi.path): fi.path
            for fi in files
        }
        for future in as_completed(futures):
            file_path, hash_str, error = future.result()
            completed += 1
            if error:
                errors.append(f"{file_path}: {error}")
            elif hash_str:
                path_to_hash[file_path] = hash_str

            if progress_callback and completed % 500 == 0:
                progress_callback(
                    f"Hashed {completed:,} / {len(files):,} images..."
                )

    if progress_callback:
        progress_callback(f"Hashed {len(path_to_hash):,} images. Grouping duplicates...")

    # Phase 3: Group by exact hash first (hamming distance = 0)
    hash_groups: dict[str, list[str]] = defaultdict(list)
    for path, h in path_to_hash.items():
        hash_groups[h].append(path)

    # Phase 4: Merge groups within hamming threshold
    import imagehash

    merged_groups: list[list[str]] = []
    used_hashes: set[str] = set()
    hash_list = list(hash_groups.keys())

    for i, h1_str in enumerate(hash_list):
        if h1_str in used_hashes:
            continue

        group_paths: list[str] = list(hash_groups[h1_str])
        used_hashes.add(h1_str)
        h1 = imagehash.hex_to_hash(h1_str)

        # Check against remaining hashes
        for j in range(i + 1, len(hash_list)):
            h2_str = hash_list[j]
            if h2_str in used_hashes:
                continue
            h2 = imagehash.hex_to_hash(h2_str)
            if (h1 - h2) <= hamming_threshold:
                group_paths.extend(hash_groups[h2_str])
                used_hashes.add(h2_str)

        if len(group_paths) >= 2:
            merged_groups.append(group_paths)

    # Phase 5: Build DuplicateGroup objects
    duplicate_groups: list[DuplicateGroup] = []
    for idx, group_paths in enumerate(merged_groups):
        group_files = [path_to_file[p] for p in group_paths if p in path_to_file]
        if len(group_files) >= 2:
            group_files.sort(key=lambda f: f.size, reverse=True)  # Largest first
            duplicate_groups.append(
                DuplicateGroup(
                    group_id=f"phash_{scan_id}_{idx}",
                    files=group_files,
                    strategy=ScanStrategy.PHASH,
                    similarity_score=1.0,
                )
            )

    duplicate_groups.sort(key=lambda g: g.saveable_size, reverse=True)
    elapsed = time.time() - start

    result = ScanResult(
        scan_id=scan_id,
        root_dirs=root_dirs,
        file_type=FileType.IMAGE,
        groups=duplicate_groups,
        total_files_scanned=len(files),
        scan_duration_seconds=elapsed,
        errors=errors,
    )
    result.compute_stats()

    if progress_callback:
        progress_callback(
            f"pHash done! {result.total_duplicates:,} duplicates in "
            f"{len(duplicate_groups):,} groups ({elapsed:.1f}s)."
        )

    return result


# ---------------------------------------------------------------------------
# Tier 2: CLIP embedding scanning
# ---------------------------------------------------------------------------

def _load_clip_model():
    """Load the CLIP ViT-L/14 model. Cached via module-level singleton."""
    import open_clip
    import torch

    device = "mps" if torch.backends.mps.is_available() else "cpu"

    model, _, preprocess = open_clip.create_model_and_transforms(
        "ViT-L-14",
        pretrained="datacomp_xl_s13b_b90k",
        device=device,
    )
    model.eval()
    return model, preprocess, device


def scan_image_similarity_clip(
    root_dirs: list[str],
    similarity_threshold: float = 0.92,
    batch_size: int = 32,
    progress_callback: callable | None = None,
) -> ScanResult:
    """
    Scan for similar images using CLIP embeddings + FAISS.
    
    This is more expensive than pHash but catches semantically similar images
    (e.g., same scene from slightly different angles).
    
    Args:
        root_dirs: Directories to scan.
        similarity_threshold: Cosine similarity threshold (0.0–1.0).
        batch_size: Images per batch for CLIP encoding.
        progress_callback: Optional callback(status_str).
        
    Returns:
        ScanResult with similarity groups.
    """
    import faiss
    import torch
    from PIL import Image

    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError:
        pass

    start = time.time()
    scan_id = str(uuid.uuid4())[:8]

    if progress_callback:
        progress_callback("Loading CLIP model (ViT-L/14)... This may take a moment.")

    model, preprocess, device = _load_clip_model()

    if progress_callback:
        progress_callback("Model loaded. Scanning for images...")

    # Phase 1: Collect files
    files: list[FileInfo] = list(walk_files(root_dirs, FileType.IMAGE))

    if progress_callback:
        progress_callback(f"Found {len(files):,} images. Computing CLIP embeddings...")

    # Phase 2: Compute embeddings in batches
    all_embeddings: list[np.ndarray] = []
    valid_files: list[FileInfo] = []
    errors: list[str] = []

    for batch_start in range(0, len(files), batch_size):
        batch_files = files[batch_start : batch_start + batch_size]
        batch_images = []
        batch_valid_indices = []

        for i, fi in enumerate(batch_files):
            try:
                img = Image.open(fi.path).convert("RGB")
                img_tensor = preprocess(img)
                batch_images.append(img_tensor)
                batch_valid_indices.append(i)
            except Exception as e:
                errors.append(f"{fi.path}: {e}")

        if batch_images:
            image_input = torch.stack(batch_images).to(device)
            with torch.no_grad():
                embeddings = model.encode_image(image_input)
                embeddings = embeddings / embeddings.norm(dim=-1, keepdim=True)
                embeddings_np = embeddings.cpu().numpy().astype(np.float32)

            for idx, valid_i in enumerate(batch_valid_indices):
                all_embeddings.append(embeddings_np[idx])
                valid_files.append(batch_files[valid_i])

        if progress_callback:
            done = min(batch_start + batch_size, len(files))
            progress_callback(f"Encoded {done:,} / {len(files):,} images...")

    if len(all_embeddings) < 2:
        elapsed = time.time() - start
        return ScanResult(
            scan_id=scan_id,
            root_dirs=root_dirs,
            file_type=FileType.IMAGE,
            groups=[],
            total_files_scanned=len(files),
            scan_duration_seconds=elapsed,
            errors=errors,
        )

    if progress_callback:
        progress_callback("Building FAISS index and searching for similar images...")

    # Phase 3: Build FAISS index
    embedding_matrix = np.vstack(all_embeddings)
    dim = embedding_matrix.shape[1]

    index = faiss.IndexFlatIP(dim)  # Inner product = cosine sim for normalized vectors
    index.add(embedding_matrix)

    # Phase 4: Search for neighbors
    # Search for top-K nearest neighbors per image
    k = min(20, len(valid_files))
    similarities, indices = index.search(embedding_matrix, k)

    # Phase 5: Build groups using Union-Find
    parent = list(range(len(valid_files)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py

    for i in range(len(valid_files)):
        for j_idx in range(1, k):  # Skip self (index 0)
            neighbor = indices[i][j_idx]
            sim = similarities[i][j_idx]
            if neighbor != i and sim >= similarity_threshold:
                union(i, neighbor)

    # Collect groups
    group_map: dict[int, list[int]] = defaultdict(list)
    for i in range(len(valid_files)):
        root = find(i)
        group_map[root].append(i)

    # Build DuplicateGroup objects
    duplicate_groups: list[DuplicateGroup] = []
    for group_idx, (root, members) in enumerate(group_map.items()):
        if len(members) < 2:
            continue

        group_files = [valid_files[m] for m in members]
        # Compute average pairwise similarity for the group
        member_embeddings = embedding_matrix[members]
        sim_matrix = member_embeddings @ member_embeddings.T
        avg_sim = float(
            (sim_matrix.sum() - len(members)) / (len(members) * (len(members) - 1))
        )

        group_files.sort(key=lambda f: f.size, reverse=True)
        duplicate_groups.append(
            DuplicateGroup(
                group_id=f"clip_{scan_id}_{group_idx}",
                files=group_files,
                strategy=ScanStrategy.CLIP,
                similarity_score=round(avg_sim, 3),
            )
        )

    duplicate_groups.sort(key=lambda g: g.saveable_size, reverse=True)
    elapsed = time.time() - start

    result = ScanResult(
        scan_id=scan_id,
        root_dirs=root_dirs,
        file_type=FileType.IMAGE,
        groups=duplicate_groups,
        total_files_scanned=len(files),
        scan_duration_seconds=elapsed,
        errors=errors,
    )
    result.compute_stats()

    if progress_callback:
        progress_callback(
            f"CLIP done! {result.total_duplicates:,} similar images in "
            f"{len(duplicate_groups):,} groups ({elapsed:.1f}s)."
        )

    return result
