"""Image duplicates page — visual comparison with preview before deletion."""

from __future__ import annotations

import os
from datetime import datetime

import humanize
import streamlit as st
from PIL import Image

from src.delete_manager import DeleteManager
from src.models import DuplicateGroup, ScanResult, ScanStrategy

# Register HEIC support
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass


def render_image_page() -> None:
    st.markdown("# 🖼️ Image Duplicates")

    phash_result: ScanResult | None = st.session_state.get("image_phash_result")
    clip_result: ScanResult | None = st.session_state.get("image_clip_result")

    if not phash_result and not clip_result:
        st.info(
            "No image scan results yet. Go to **🏠 Dashboard** and run an image scan first.",
            icon="ℹ️",
        )
        return

    # --- Tab between scan types ---
    tabs = []
    tab_labels = []
    if phash_result and phash_result.groups:
        tab_labels.append(f"⚡ pHash ({len(phash_result.groups)} groups)")
    if clip_result and clip_result.groups:
        tab_labels.append(f"🧠 CLIP ({len(clip_result.groups)} groups)")

    if not tab_labels:
        st.info("Scans completed but no duplicates or similar images found.", icon="🎉")
        return

    tabs = st.tabs(tab_labels)

    tab_idx = 0
    if phash_result and phash_result.groups:
        with tabs[tab_idx]:
            _render_image_results(phash_result, "phash")
        tab_idx += 1

    if clip_result and clip_result.groups:
        with tabs[tab_idx]:
            _render_image_results(clip_result, "clip")


def _render_image_results(result: ScanResult, prefix: str) -> None:
    """Render image duplicate results with visual previews."""

    # --- Summary ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Images", f"{result.total_files_scanned:,}")
    with col2:
        st.metric("Groups", f"{len(result.groups):,}")
    with col3:
        st.metric("Duplicates", f"{result.total_duplicates:,}")
    with col4:
        st.metric("Space Savings", humanize.naturalsize(result.total_saveable_bytes))

    st.markdown("---")

    # --- Bulk actions ---
    bcol1, bcol2, bcol3 = st.columns(3)
    with bcol1:
        if st.button(
            "🗑️ Select Duplicates (Keep Largest)",
            key=f"{prefix}_bulk_largest",
            use_container_width=True,
        ):
            _bulk_select_keep_largest(result)
            st.rerun()
    with bcol2:
        if st.button(
            "📅 Select Duplicates (Keep Newest)",
            key=f"{prefix}_bulk_newest",
            use_container_width=True,
        ):
            _bulk_select_keep_newest(result)
            st.rerun()
    with bcol3:
        if st.button(
            "❌ Clear Selection",
            key=f"{prefix}_clear_sel",
            use_container_width=True,
        ):
            st.session_state.files_to_delete = set()
            st.rerun()

    # Selected count
    selected = st.session_state.get("files_to_delete", set())
    all_files_in_result = {fi.path for g in result.groups for fi in g.files}
    img_selected = selected & all_files_in_result

    if img_selected:
        total_size = sum(
            fi.size
            for g in result.groups
            for fi in g.files
            if fi.path in img_selected
        )
        st.warning(
            f"**{len(img_selected)}** images selected for deletion "
            f"(**{humanize.naturalsize(total_size)}**)",
            icon="⚠️",
        )

        # --- PREVIEW BEFORE DELETE ---
        with st.expander("👁️ Preview files to be deleted", expanded=False):
            _render_deletion_preview(img_selected, result)

        if st.button(
            "🗑️ Move Selected to Trash",
            key=f"{prefix}_delete_btn",
            type="primary",
            use_container_width=True,
        ):
            _execute_image_deletion(list(img_selected), result, prefix)

    st.markdown("---")

    # --- View mode toggle ---
    view_mode = st.radio(
        "View mode:",
        ["🖼️ Grid (Side-by-side)", "📋 List"],
        horizontal=True,
        key=f"{prefix}_view_mode",
    )

    # --- Pagination ---
    PAGE_SIZE = 10
    total_pages = max(1, (len(result.groups) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = st.number_input(
        f"Page (1–{total_pages})",
        min_value=1,
        max_value=total_pages,
        value=1,
        key=f"{prefix}_page_num",
    )
    page_groups = result.groups[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]

    # --- Render groups ---
    for group_idx, group in enumerate(page_groups):
        global_idx = (page - 1) * PAGE_SIZE + group_idx
        if "Grid" in view_mode:
            _render_image_group_grid(group, prefix, global_idx)
        else:
            _render_image_group_list(group, prefix, global_idx)


def _render_image_group_grid(group: DuplicateGroup, prefix: str, idx: int) -> None:
    """Render a group as a side-by-side image grid with checkboxes."""
    sim_label = ""
    if group.strategy == ScanStrategy.CLIP:
        sim_label = f" — Similarity: {group.similarity_score:.1%}"

    header = (
        f"Group {idx + 1}: {group.count} images, "
        f"save {humanize.naturalsize(group.saveable_size)}{sim_label}"
    )

    with st.expander(header, expanded=idx < 3):
        selected = st.session_state.get("files_to_delete", set())

        # Create columns based on number of images (max 5 per row)
        n = len(group.files)
        cols_per_row = min(n, 5)

        for row_start in range(0, n, cols_per_row):
            row_files = group.files[row_start : row_start + cols_per_row]
            cols = st.columns(cols_per_row)

            for col_idx, fi in enumerate(row_files):
                abs_idx = row_start + col_idx
                with cols[col_idx]:
                    # Thumbnail
                    try:
                        img = Image.open(fi.path)
                        img.thumbnail((300, 300))
                        st.image(img, use_container_width=True)
                    except Exception:
                        st.markdown("⚠️ *Cannot preview*")

                    # Info
                    st.markdown(
                        f"**{fi.name}**  \n"
                        f"📐 {humanize.naturalsize(fi.size)}  \n"
                        f"📅 {datetime.fromtimestamp(fi.mtime).strftime('%Y-%m-%d')}"
                    )

                    dir_name = os.path.basename(os.path.dirname(fi.path))
                    st.caption(f"📁 .../{dir_name}/")

                    # Delete checkbox
                    key = f"{prefix}_del_{idx}_{abs_idx}"
                    is_selected = fi.path in selected
                    default_val = is_selected if fi.path in selected else (abs_idx > 0)

                    if st.checkbox("Delete", value=default_val, key=key):
                        selected.add(fi.path)
                    else:
                        selected.discard(fi.path)

        st.session_state.files_to_delete = selected


def _render_image_group_list(group: DuplicateGroup, prefix: str, idx: int) -> None:
    """Render a group as a vertical list with inline thumbnails."""
    sim_label = ""
    if group.strategy == ScanStrategy.CLIP:
        sim_label = f" — Similarity: {group.similarity_score:.1%}"

    header = (
        f"Group {idx + 1}: {group.count} images, "
        f"save {humanize.naturalsize(group.saveable_size)}{sim_label}"
    )

    with st.expander(header, expanded=idx < 3):
        selected = st.session_state.get("files_to_delete", set())

        for i, fi in enumerate(group.files):
            col_thumb, col_info, col_action = st.columns([1, 3, 1])

            with col_thumb:
                try:
                    img = Image.open(fi.path)
                    img.thumbnail((150, 150))
                    st.image(img, use_container_width=True)
                except Exception:
                    st.markdown("⚠️")

            with col_info:
                st.markdown(f"**{fi.name}**")
                st.markdown(
                    f"📐 {humanize.naturalsize(fi.size)} · "
                    f"📅 {datetime.fromtimestamp(fi.mtime).strftime('%Y-%m-%d %H:%M')}"
                )
                st.caption(f"📁 `{fi.path}`")

            with col_action:
                key = f"{prefix}_del_list_{idx}_{i}"
                is_selected = fi.path in selected
                default_val = is_selected if fi.path in selected else (i > 0)

                if st.checkbox("Delete", value=default_val, key=key):
                    selected.add(fi.path)
                else:
                    selected.discard(fi.path)

            if i < len(group.files) - 1:
                st.divider()

        st.session_state.files_to_delete = selected


def _render_deletion_preview(selected_paths: set[str], result: ScanResult) -> None:
    """Show a preview gallery of all images about to be deleted."""
    st.markdown("### Files that will be moved to trash:")
    st.markdown("Review these carefully before proceeding.")

    preview_paths = list(selected_paths)[:50]  # Cap at 50 for performance

    cols_per_row = 6
    for row_start in range(0, len(preview_paths), cols_per_row):
        row_paths = preview_paths[row_start : row_start + cols_per_row]
        cols = st.columns(cols_per_row)
        for col_idx, path in enumerate(row_paths):
            with cols[col_idx]:
                try:
                    img = Image.open(path)
                    img.thumbnail((200, 200))
                    st.image(img, use_container_width=True)
                    basename = os.path.basename(path)
                    st.caption(basename[:25] + "..." if len(basename) > 25 else basename)
                except Exception:
                    st.markdown(f"⚠️ `{os.path.basename(path)}`")

    if len(selected_paths) > 50:
        st.info(f"Showing first 50 of {len(selected_paths)} selected images.")


def _bulk_select_keep_largest(result: ScanResult) -> None:
    """Keep the largest file in each group, mark rest for deletion."""
    selected = st.session_state.get("files_to_delete", set())
    for group in result.groups:
        largest = max(group.files, key=lambda f: f.size)
        for fi in group.files:
            if fi.path != largest.path:
                selected.add(fi.path)
    st.session_state.files_to_delete = selected


def _bulk_select_keep_newest(result: ScanResult) -> None:
    """Keep the newest file in each group, mark rest for deletion."""
    selected = st.session_state.get("files_to_delete", set())
    for group in result.groups:
        newest = max(group.files, key=lambda f: f.mtime)
        for fi in group.files:
            if fi.path != newest.path:
                selected.add(fi.path)
    st.session_state.files_to_delete = selected


def _execute_image_deletion(
    file_paths: list[str], result: ScanResult, prefix: str
) -> None:
    """Move selected images to trash."""
    dm: DeleteManager = st.session_state.delete_manager
    moved, bytes_freed, errors = dm.move_to_trash(file_paths)

    if errors:
        for err in errors:
            st.error(err)

    st.success(
        f"✅ Moved **{moved}** images to trash. "
        f"Freed **{humanize.naturalsize(bytes_freed)}**."
    )

    # Clean up state
    st.session_state.files_to_delete -= set(file_paths)

    for group in result.groups:
        group.files = [f for f in group.files if f.path not in file_paths]
    result.groups = [g for g in result.groups if len(g.files) >= 2]
    result.compute_stats()
