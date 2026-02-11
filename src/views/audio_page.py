"""Audio duplicates page — review, preview, and manage audio duplicate groups."""

from __future__ import annotations

import os

import humanize
import streamlit as st

from src.delete_manager import DeleteManager
from src.models import DuplicateGroup, ScanResult


def render_audio_page() -> None:
    st.markdown("# 🎵 Audio Duplicates")

    result: ScanResult | None = st.session_state.get("audio_result")

    if not result or not result.groups:
        st.info(
            "No audio scan results yet. Go to **🏠 Dashboard** and run an audio scan first.",
            icon="ℹ️",
        )
        return

    # --- Summary bar ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Files", f"{result.total_files_scanned:,}")
    with col2:
        st.metric("Duplicate Groups", f"{len(result.groups):,}")
    with col3:
        st.metric("Duplicate Files", f"{result.total_duplicates:,}")
    with col4:
        st.metric("Space Savings", humanize.naturalsize(result.total_saveable_bytes))

    st.markdown("---")

    # --- Bulk actions ---
    st.markdown("### ⚡ Bulk Actions")
    bcol1, bcol2, bcol3 = st.columns(3)
    with bcol1:
        if st.button(
            "🗑️ Select All Duplicates (Keep First)",
            key="bulk_keep_first",
            use_container_width=True,
        ):
            _bulk_select_keep_first(result)
            st.rerun()
    with bcol2:
        if st.button(
            "📅 Select All Duplicates (Keep Newest)",
            key="bulk_keep_newest",
            use_container_width=True,
        ):
            _bulk_select_keep_newest(result)
            st.rerun()
    with bcol3:
        if st.button("❌ Clear Selection", key="clear_audio_selection", use_container_width=True):
            st.session_state.files_to_delete = set()
            st.rerun()

    # Show selected count
    selected = st.session_state.get("files_to_delete", set())
    audio_selected = {f for f in selected if any(
        f in [fi.path for fi in g.files]
        for g in result.groups
    )}
    if audio_selected:
        total_selected_size = 0
        for g in result.groups:
            for fi in g.files:
                if fi.path in audio_selected:
                    total_selected_size += fi.size

        st.warning(
            f"**{len(audio_selected)}** files selected for deletion "
            f"(**{humanize.naturalsize(total_selected_size)}**)",
            icon="⚠️",
        )
        if st.button(
            "🗑️ Move Selected to Trash",
            key="delete_audio_selected",
            type="primary",
            use_container_width=True,
        ):
            _execute_deletion(list(audio_selected))

    st.markdown("---")

    # --- Filter/Sort ---
    sort_by = st.selectbox(
        "Sort by:",
        ["Space savings (largest first)", "Number of copies", "Filename"],
        key="audio_sort",
    )

    groups = list(result.groups)
    if sort_by == "Number of copies":
        groups.sort(key=lambda g: g.count, reverse=True)
    elif sort_by == "Filename":
        groups.sort(key=lambda g: g.files[0].name.lower())

    # Search filter
    search = st.text_input("🔍 Filter by filename:", key="audio_search")
    if search:
        search_lower = search.lower()
        groups = [g for g in groups if search_lower in g.files[0].name.lower()]

    st.markdown(f"Showing **{len(groups)}** duplicate groups")

    # --- Paginated group display ---
    PAGE_SIZE = 20
    total_pages = max(1, (len(groups) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = st.number_input(
        f"Page (1–{total_pages})",
        min_value=1,
        max_value=total_pages,
        value=1,
        key="audio_page_num",
    )
    page_groups = groups[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]

    for group in page_groups:
        _render_audio_group(group)


from src.models import DuplicateGroup, ScanResult, ScanStrategy


def _render_audio_group(group: DuplicateGroup) -> None:
    """Render a single audio duplicate group."""
    names = {f.name for f in group.files}
    
    if len(names) == 1:
        title = f"**{list(names)[0]}**"
    else:
        # If names differ, show the most common one or "Content Match"
        title = f"**Content Match** (e.g. {group.files[0].name})"

    strategy_icon = "🎵" if group.strategy == ScanStrategy.FINGERPRINT else "⚡"
    
    header = (
        f"{strategy_icon} {title} — "
        f"{group.count} copies, "
        f"save {humanize.naturalsize(group.saveable_size)}"
    )

    with st.expander(header, expanded=False):
        selected = st.session_state.get("files_to_delete", set())

        for i, fi in enumerate(group.files):
            col1, col2, col3, col4 = st.columns([4, 1, 1, 1])

            with col1:
                # Show directory path for context
                dir_path = os.path.dirname(fi.path)
                st.markdown(f"📁 `{dir_path}/`")
                st.markdown(f"**{fi.name}**")

            with col2:
                st.markdown(f"**{humanize.naturalsize(fi.size)}**")

            with col3:
                from datetime import datetime
                mtime_str = datetime.fromtimestamp(fi.mtime).strftime("%Y-%m-%d")
                st.markdown(f"📅 {mtime_str}")

            with col4:
                is_selected = fi.path in selected
                key = f"audio_del_{group.group_id}_{i}"

                if i == 0:
                    # First file — default to "keep"
                    if st.checkbox(
                        "Delete",
                        value=is_selected,
                        key=key,
                    ):
                        selected.add(fi.path)
                    else:
                        selected.discard(fi.path)
                else:
                    if st.checkbox(
                        "Delete",
                        value=is_selected if fi.path in selected else True,
                        key=key,
                    ):
                        selected.add(fi.path)
                    else:
                        selected.discard(fi.path)

            st.session_state.files_to_delete = selected


def _bulk_select_keep_first(result: ScanResult) -> None:
    """Select all duplicates for deletion, keeping the first in each group."""
    selected = st.session_state.get("files_to_delete", set())
    for group in result.groups:
        for fi in group.files[1:]:
            selected.add(fi.path)
    st.session_state.files_to_delete = selected


def _bulk_select_keep_newest(result: ScanResult) -> None:
    """Select all duplicates for deletion, keeping the newest in each group."""
    selected = st.session_state.get("files_to_delete", set())
    for group in result.groups:
        newest = max(group.files, key=lambda f: f.mtime)
        for fi in group.files:
            if fi.path != newest.path:
                selected.add(fi.path)
    st.session_state.files_to_delete = selected


def _execute_deletion(file_paths: list[str]) -> None:
    """Move selected files to trash."""
    dm: DeleteManager = st.session_state.delete_manager
    moved, bytes_freed, errors = dm.move_to_trash(file_paths)

    if errors:
        for err in errors:
            st.error(err)

    st.success(
        f"✅ Moved **{moved}** files to trash. "
        f"Freed **{humanize.naturalsize(bytes_freed)}**."
    )

    # Remove deleted files from session state
    st.session_state.files_to_delete -= set(file_paths)

    # Remove deleted files from results
    result = st.session_state.audio_result
    if result:
        for group in result.groups:
            group.files = [f for f in group.files if f.path not in file_paths]
        result.groups = [g for g in result.groups if len(g.files) >= 2]
        result.compute_stats()
