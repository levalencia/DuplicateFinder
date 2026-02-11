"""Report generator — creates .txt reports of duplicate scan results."""

from __future__ import annotations

from datetime import datetime

import humanize

from src.models import ScanResult, ScanStrategy


def generate_report(
    audio_result: ScanResult | None = None,
    image_phash_result: ScanResult | None = None,
    image_clip_result: ScanResult | None = None,
) -> str:
    """
    Generate a human-readable .txt report of all scan results.
    
    Returns: Report content as a string.
    """
    lines: list[str] = []
    lines.append("=" * 80)
    lines.append("  DUPLICATE FINDER REPORT")
    lines.append(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("=" * 80)
    lines.append("")

    total_saveable = 0

    # --- Audio Section ---
    if audio_result and audio_result.groups:
        lines.append("-" * 80)
        lines.append("  AUDIO DUPLICATES (Same Name + Same Size)")
        lines.append("-" * 80)
        lines.append(f"  Directories scanned: {', '.join(audio_result.root_dirs)}")
        lines.append(f"  Total audio files:   {audio_result.total_files_scanned:,}")
        lines.append(f"  Duplicate groups:    {len(audio_result.groups):,}")
        lines.append(f"  Duplicate files:     {audio_result.total_duplicates:,}")
        lines.append(
            f"  Space savings:       {humanize.naturalsize(audio_result.total_saveable_bytes)}"
        )
        lines.append(f"  Scan duration:       {audio_result.scan_duration_seconds:.1f}s")
        lines.append("")

        for i, group in enumerate(audio_result.groups, 1):
            lines.append(f"  Group {i}: \"{group.files[0].name}\" "
                         f"({humanize.naturalsize(group.files[0].size)}) "
                         f"— {group.count} copies, "
                         f"save {humanize.naturalsize(group.saveable_size)}")
            for f in group.files:
                lines.append(f"    • {f.path}")
            lines.append("")

        total_saveable += audio_result.total_saveable_bytes

    # --- Image pHash Section ---
    if image_phash_result and image_phash_result.groups:
        lines.append("-" * 80)
        lines.append("  IMAGE DUPLICATES — Perceptual Hash (Near-Exact)")
        lines.append("-" * 80)
        lines.append(f"  Directories scanned: {', '.join(image_phash_result.root_dirs)}")
        lines.append(f"  Total images:        {image_phash_result.total_files_scanned:,}")
        lines.append(f"  Duplicate groups:    {len(image_phash_result.groups):,}")
        lines.append(f"  Duplicate files:     {image_phash_result.total_duplicates:,}")
        lines.append(
            f"  Space savings:       "
            f"{humanize.naturalsize(image_phash_result.total_saveable_bytes)}"
        )
        lines.append(f"  Scan duration:       {image_phash_result.scan_duration_seconds:.1f}s")
        lines.append("")

        for i, group in enumerate(image_phash_result.groups, 1):
            lines.append(f"  Group {i}: {group.count} similar images, "
                         f"save {humanize.naturalsize(group.saveable_size)}")
            for f in group.files:
                lines.append(f"    • {f.path} ({humanize.naturalsize(f.size)})")
            lines.append("")

        total_saveable += image_phash_result.total_saveable_bytes

    # --- Image CLIP Section ---
    if image_clip_result and image_clip_result.groups:
        lines.append("-" * 80)
        lines.append("  SIMILAR IMAGES — CLIP Semantic Similarity")
        lines.append("-" * 80)
        lines.append(f"  Directories scanned: {', '.join(image_clip_result.root_dirs)}")
        lines.append(f"  Total images:        {image_clip_result.total_files_scanned:,}")
        lines.append(f"  Similarity groups:   {len(image_clip_result.groups):,}")
        lines.append(f"  Similar files:       {image_clip_result.total_duplicates:,}")
        lines.append(
            f"  Potential savings:   "
            f"{humanize.naturalsize(image_clip_result.total_saveable_bytes)}"
        )
        lines.append(f"  Scan duration:       {image_clip_result.scan_duration_seconds:.1f}s")
        lines.append("")

        for i, group in enumerate(image_clip_result.groups, 1):
            lines.append(
                f"  Group {i}: {group.count} similar images "
                f"(similarity: {group.similarity_score:.1%}), "
                f"save {humanize.naturalsize(group.saveable_size)}"
            )
            for f in group.files:
                lines.append(f"    • {f.path} ({humanize.naturalsize(f.size)})")
            lines.append("")

        total_saveable += image_clip_result.total_saveable_bytes

    # --- Summary ---
    lines.append("=" * 80)
    lines.append(f"  TOTAL POTENTIAL SPACE SAVINGS: {humanize.naturalsize(total_saveable)}")
    lines.append("=" * 80)
    lines.append("")

    return "\n".join(lines)
