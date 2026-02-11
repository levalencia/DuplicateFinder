"""Dashboard page — overview stats and scan controls."""

from __future__ import annotations

import streamlit as st
import humanize

from src.models import ScanResult


# Default scan directories
AUDIO_DIRS = ["/Volumes/T9/Colecciones de Musica"]
IMAGE_DIRS = [
    "/Volumes/T9/Luis/GooglePhotosMedia",
    "/Volumes/T9/Luis/VideosGOoglePhotos",
    "/Volumes/T9/Luis/fotos lucho",
]


def render_dashboard() -> None:
    st.markdown("# 🏠 Dashboard")
    st.markdown("Scan your T9 volume for duplicate audio files and similar images.")
    st.markdown("---")

    # --- Quick Stats ---
    col1, col2, col3, col4 = st.columns(4)

    audio_result: ScanResult | None = st.session_state.get("audio_result")
    phash_result: ScanResult | None = st.session_state.get("image_phash_result")
    clip_result: ScanResult | None = st.session_state.get("image_clip_result")

    with col1:
        audio_dupes = audio_result.total_duplicates if audio_result else 0
        st.metric("🎵 Audio Duplicates", f"{audio_dupes:,}")
    with col2:
        phash_dupes = phash_result.total_duplicates if phash_result else 0
        st.metric("🖼️ Image Dupes (pHash)", f"{phash_dupes:,}")
    with col3:
        clip_dupes = clip_result.total_duplicates if clip_result else 0
        st.metric("🤖 Similar Images (CLIP)", f"{clip_dupes:,}")
    with col4:
        total_savings = sum(
            r.total_saveable_bytes
            for r in [audio_result, phash_result, clip_result]
            if r
        )
        st.metric("💾 Space Savings", humanize.naturalsize(total_savings))

    st.markdown("---")

    # --- Scan Controls ---
    st.markdown("## 🔎 Start a Scan")

    tab_audio, tab_image, tab_space = st.tabs(["🎵 Audio Scan", "🖼️ Image Scan", "💾 Space Usage"])

    with tab_audio:
        _render_audio_scan_controls()

    with tab_image:
        _render_image_scan_controls()

    with tab_space:
        _render_space_scan_controls()


def _render_audio_scan_controls() -> None:
    st.markdown("### Audio Duplicate Scan")
    st.markdown(
        "Finds duplicates using either metadata (fast) or acoustic fingerprinting (robust)."
    )

    scan_type = st.radio(
        "Scan Strategy:",
        ["⚡ Fast — Name + Size", "🎵 Robust — Acoustic Fingerprint (Chromaprint)"],
        key="audio_scan_type",
        help=(
            "**Fast**: Matches files with same name and exact same size.\n\n"
            "**Robust**: Decodes audio and computes digital fingerprints. "
            "Slower, but finds renamed/tagged duplicates with identical audio content."
        ),
    )

    st.markdown(f"**Scan directory:** `{AUDIO_DIRS[0]}`")

    custom_dir = st.text_input(
        "Or enter a custom directory:",
        key="audio_custom_dir",
        placeholder="/Volumes/T9/some/other/folder",
    )

    scan_dirs = [custom_dir] if custom_dir.strip() else AUDIO_DIRS

    use_fingerprint = "Robust" in scan_type
    force_rescan = st.checkbox("🔄 Force Rescan (Clear cache for these folders)", key="audio_force_rescan")

    if st.button(
        "🚀 Start Audio Scan",
        key="start_audio_scan",
        type="primary",
        use_container_width=True,
    ):
        _run_audio_scan(scan_dirs, use_fingerprint, force_rescan)


def _run_audio_scan(scan_dirs: list[str], use_fingerprint: bool, force_rescan: bool = False) -> None:
    from src.scanner.audio_scanner import scan_audio_duplicates, scan_audio_duplicates_fingerprint
    from src.database import DatabaseManager

    if force_rescan:
        db = DatabaseManager()
        db.clear_cache_for_paths(scan_dirs)

    progress_bar = st.progress(0, text="Starting audio scan...")
    status_text = st.empty()

    def on_progress(msg: str) -> None:
        import logging
        logging.info(f"[Audio Scan] {msg}")
        status_text.markdown(f"⏳ {msg}")

    with st.spinner("Scanning audio files..."):
        if use_fingerprint:
            result = scan_audio_duplicates_fingerprint(
                scan_dirs, progress_callback=on_progress
            )
        else:
            result = scan_audio_duplicates(scan_dirs, progress_callback=on_progress)

    progress_bar.progress(100, text="Audio scan complete!")
    st.session_state.audio_result = result

    st.success(
        f"✅ Found **{result.total_duplicates:,}** duplicates in "
        f"**{len(result.groups):,}** groups from "
        f"**{result.total_files_scanned:,}** files. "
        f"Potential savings: **{humanize.naturalsize(result.total_saveable_bytes)}**. "
        f"Took {result.scan_duration_seconds:.1f}s."
    )

    st.info("👉 Head to **🎵 Audio Duplicates** page to review and manage.")


def _render_image_scan_controls() -> None:
    st.markdown("### Image Duplicate Scan")
    st.markdown("Choose a detection method:")

    scan_method = st.radio(
        "Method:",
        ["⚡ Fast — Perceptual Hash (pHash)", "🧠 Smart — CLIP AI Similarity"],
        key="image_scan_method",
        help=(
            "**pHash**: Fast, catches exact/near-exact duplicates (resized, recompressed).\n\n"
            "**CLIP**: Slower but catches semantically similar images "
            "(same scene, different angle)."
        ),
    )

    st.markdown("**Scan directories:**")
    for d in IMAGE_DIRS:
        st.markdown(f"- `{d}`")

    custom_dir = st.text_input(
        "Or enter a custom directory:",
        key="image_custom_dir",
        placeholder="/Volumes/T9/Luis/some/subfolder",
    )

    scan_dirs = [custom_dir] if custom_dir.strip() else IMAGE_DIRS
    
    # Common settings
    force_rescan = st.checkbox("🔄 Force Rescan (Clear cache for these folders)", key="image_force_rescan")

    if "pHash" in scan_method:
        threshold = st.slider(
            "Hamming distance threshold (lower = stricter)",
            min_value=0,
            max_value=30,
            value=10,
            key="phash_threshold",
            help="0 = pixel-identical hashes only. 10 = allows minor differences. 20+ = very loose.",
        )

        workers = st.slider(
            "Parallel workers",
            min_value=1,
            max_value=8,
            value=4,
            key="phash_workers",
        )

        if st.button(
            "🚀 Start pHash Scan",
            key="start_phash_scan",
            type="primary",
            use_container_width=True,
        ):
            _run_phash_scan(scan_dirs, threshold, workers, force_rescan)
    else:
        sim_threshold = st.slider(
            "Similarity threshold (higher = stricter)",
            min_value=0.80,
            max_value=0.99,
            value=0.92,
            step=0.01,
            key="clip_threshold",
            help="0.92 = good default. 0.95+ = very similar only. 0.85 = loose matching.",
        )

        batch_size = st.slider(
            "Batch size (higher = faster but more memory)",
            min_value=8,
            max_value=128,
            value=32,
            step=8,
            key="clip_batch_size",
        )

        st.warning(
            "⚠️ CLIP scan downloads a ~1.7GB model on first run and is slower than pHash. "
            "Consider starting with a small folder to test.",
            icon="⚠️",
        )

        if st.button(
            "🚀 Start CLIP Scan",
            key="start_clip_scan",
            type="primary",
            use_container_width=True,
        ):
            _run_clip_scan(scan_dirs, sim_threshold, batch_size, force_rescan)


def _run_phash_scan(scan_dirs: list[str], threshold: int, workers: int, force_rescan: bool = False) -> None:
    from src.scanner.image_scanner import scan_image_duplicates_phash
    from src.database import DatabaseManager

    if force_rescan:
        db = DatabaseManager()
        db.clear_cache_for_paths(scan_dirs)

    progress_bar = st.progress(0, text="Starting pHash image scan...")
    status_text = st.empty()

    def on_progress(msg: str) -> None:
        import logging
        logging.info(f"[pHash Scan] {msg}")
        status_text.markdown(f"⏳ {msg}")

    with st.spinner("Scanning images with perceptual hashing..."):
        result = scan_image_duplicates_phash(
            scan_dirs,
            hamming_threshold=threshold,
            max_workers=workers,
            progress_callback=on_progress,
        )

    progress_bar.progress(100, text="pHash scan complete!")
    st.session_state.image_phash_result = result

    st.success(
        f"✅ Found **{result.total_duplicates:,}** near-duplicate images in "
        f"**{len(result.groups):,}** groups from "
        f"**{result.total_files_scanned:,}** images. "
        f"Potential savings: **{humanize.naturalsize(result.total_saveable_bytes)}**. "
        f"Took {result.scan_duration_seconds:.1f}s."
    )

    if result.errors:
        with st.expander(f"⚠️ {len(result.errors)} errors during scan"):
            for err in result.errors[:50]:
                st.text(err)

    st.info("👉 Head to **🖼️ Image Duplicates** page to review.")


def _run_clip_scan(
    scan_dirs: list[str], threshold: float, batch_size: int, force_rescan: bool = False
) -> None:
    from src.scanner.image_scanner import scan_image_similarity_clip
    from src.database import DatabaseManager

    if force_rescan:
        db = DatabaseManager()
        db.clear_cache_for_paths(scan_dirs)

    progress_bar = st.progress(0, text="Starting CLIP scan...")
    status_text = st.empty()

    def on_progress(msg: str) -> None:
        import logging
        logging.info(f"[CLIP Scan] {msg}")
        status_text.markdown(f"⏳ {msg}")

    with st.spinner("Scanning images with CLIP AI... This may take a while."):
        result = scan_image_similarity_clip(
            scan_dirs,
            similarity_threshold=threshold,
            batch_size=batch_size,
            progress_callback=on_progress,
        )

    progress_bar.progress(100, text="CLIP scan complete!")
    st.session_state.image_clip_result = result

    st.success(
        f"✅ Found **{result.total_duplicates:,}** similar images in "
        f"**{len(result.groups):,}** groups from "
        f"**{result.total_files_scanned:,}** images. "
        f"Potential savings: **{humanize.naturalsize(result.total_saveable_bytes)}**. "
        f"Took {result.scan_duration_seconds:.1f}s."
    )

    if result.errors:
        with st.expander(f"⚠️ {len(result.errors)} errors during scan"):
            for err in result.errors[:50]:
                st.text(err)

    st.info("👉 Head to **🖼️ Image Duplicates** page to review.")


def _render_space_scan_controls() -> None:
    st.markdown("### Large Items Scan")
    st.markdown(
        "Finds the **Top 100 Largest Files** and **Top 20 Largest Folders** (deepest level). "
        "Useful for manual cleanup of space-hungry items."
    )

    st.markdown("**Common scan directories:**")
    all_common = list(set(AUDIO_DIRS + IMAGE_DIRS))
    for d in all_common:
        st.markdown(f"- `{d}`")

    custom_dir = st.text_input(
        "Or enter a custom directory:",
        key="space_custom_dir",
        placeholder="/Volumes/T9/",
    )

    scan_dirs = [custom_dir] if custom_dir.strip() else all_common

    if st.button(
        "🚀 Start Space Analysis",
        key="start_space_scan",
        type="primary",
        use_container_width=True,
    ):
        _run_space_scan(scan_dirs)


def _run_space_scan(scan_dirs: list[str]) -> None:
    from src.scanner.space_analyzer import scan_space_usage

    progress_bar = st.progress(0, text="Starting space analysis...")
    status_text = st.empty()

    def on_progress(msg: str) -> None:
        import logging
        logging.info(f"[Space Analysis] {msg}")
        status_text.markdown(f"⏳ {msg}")

    with st.spinner("Analyzing disk space usage..."):
        result = scan_space_usage(scan_dirs, progress_callback=on_progress)

    progress_bar.progress(100, text="Analysis complete!")
    st.session_state.space_analysis_result = result

    st.success(
        f"✅ Analyzed space usage. Found **{len(result.top_files)}** large files "
        f"and **{len(result.top_folders)}** large folders. "
        f"Took {result.scan_duration_seconds:.1f}s."
    )

    st.info("👉 Head to **💾 Space Analysis** page to review and delete.")
