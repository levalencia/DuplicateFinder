"""Space analysis page — Top 100 Largest Files and Top 20 Largest Folders."""

from __future__ import annotations

import os
import streamlit as st
import humanize
from datetime import datetime

from src.space_models import SpaceAnalysisResult, LargeFolder
from src.delete_manager import DeleteManager
from src.models import FileInfo

def render_space_page() -> None:
    st.markdown("# 💾 Space Analysis")
    st.markdown("Identify the largest files and subdirectories taking up space on your drive.")

    result: SpaceAnalysisResult | None = st.session_state.get("space_analysis_result")

    if not result:
        st.info(
            "No space analysis results yet. Go to **🏠 Dashboard** and run a 'Large Items Scan'.",
            icon="ℹ️",
        )
        return

    st.markdown("---")

    tab_files, tab_folders = st.tabs(["📄 Top 100 Largest Files", "📁 Top 20 Largest Folders"])

    with tab_files:
        _render_large_files(result.top_files)

    with tab_folders:
        _render_large_folders(result.top_folders)


def _render_large_files(files: list[FileInfo]) -> None:
    if not files:
        st.write("No large files found.")
        return

    st.markdown(f"### Top {len(files)} Largest Files")
    
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("✅ Select All", use_container_width=True):
            for fi in files:
                st.session_state[f"cb_del_{fi.path}"] = True
            st.rerun()
    with col_b:
        if st.button("❌ Unselect All", use_container_width=True):
            for fi in files:
                st.session_state[f"cb_del_{fi.path}"] = False
            st.rerun()

    st.markdown("---")

    selected_paths = []
    for i, fi in enumerate(files):
        col1, col2, col3, col4 = st.columns([3, 1, 1, 1])

        with col1:
            st.markdown(f"**{fi.name}**")
            st.caption(f"📁 `{os.path.dirname(fi.path)}/`")

        with col2:
            st.write(humanize.naturalsize(fi.size))

        with col3:
            mtime = datetime.fromtimestamp(fi.mtime).strftime("%Y-%m-%d")
            st.caption(f"📅 {mtime}")

        with col4:
            # Source of truth is the keyed checkbox itself
            key = f"cb_del_{fi.path}"
            if st.checkbox("Delete", key=key):
                selected_paths.append(fi.path)
    
    if selected_paths:
        st.markdown("---")
        st.warning(f"Total selected for deletion: **{len(selected_paths)}** files")
        if st.button("🗑️ Move Selected Files to Trash", type="primary", use_container_width=True):
            _execute_deletion(selected_paths)
            # Clear checkboxes after deletion
            for path in selected_paths:
                if f"cb_del_{path}" in st.session_state:
                    del st.session_state[f"cb_del_{path}"]
            st.rerun()


def _render_large_folders(folders: list[LargeFolder]) -> None:
    if not folders:
        st.write("No large folders found.")
        return

    st.markdown(f"### Top {len(folders)} Largest Folders (Deepest Level)")
    st.info("These are folders that contain significant data, prioritizing sub-folders over root containers.")

    for i, folder in enumerate(folders):
        col1, col2, col3 = st.columns([3, 1, 1])

        with col1:
            st.markdown(f"📁 **{folder.path}**")
            st.caption(f"{folder.file_count} files in this branch")

        with col2:
            st.markdown(f"### {humanize.naturalsize(folder.total_size)}")

        with col3:
            if st.button("🗑️ Delete Folder", key=f"del_folder_{i}", type="secondary", help="Move whole folder to trash"):
                st.session_state.confirm_folder_delete = folder.path
                st.rerun()

    if st.session_state.get("confirm_folder_delete"):
        path = st.session_state.confirm_folder_delete
        st.markdown(f"### ⚠️ Confirm Folder Deletion")
        st.warning(f"Are you sure you want to move the **entire folder** to trash?\n\n`{path}`")
        
        c1, c2 = st.columns(2)
        with c1:
            if st.button("🔥 YES, Delete Folder", type="primary", use_container_width=True):
                _execute_folder_deletion(path)
                st.session_state.confirm_folder_delete = None
                st.rerun()
        with c2:
            if st.button("❌ Cancel", use_container_width=True):
                st.session_state.confirm_folder_delete = None
                st.rerun()


def _execute_deletion(file_paths: list[str]) -> None:
    dm: DeleteManager = st.session_state.delete_manager
    moved, bytes_freed, errors = dm.move_to_trash(file_paths)
    if errors:
        for err in errors: st.error(err)
    st.success(f"✅ Moved {moved} files to trash. Freed {humanize.naturalsize(bytes_freed)}.")
    st.session_state.files_to_delete = set()
    # Update result
    if st.session_state.space_analysis_result:
        res = st.session_state.space_analysis_result
        res.top_files = [f for f in res.top_files if f.path not in file_paths]


def _execute_folder_deletion(folder_path: str) -> None:
    dm: DeleteManager = st.session_state.delete_manager
    all_files = []
    for root, _, files in os.walk(folder_path):
        for f in files:
            all_files.append(os.path.join(root, f))
    
    if not all_files:
        st.warning("Folder is empty or could not be read.")
        return

    moved, bytes_freed, errors = dm.move_to_trash(all_files)
    if errors:
        for err in errors: st.error(err)
    st.success(f"✅ Moved {moved} files to trash. Freed {humanize.naturalsize(bytes_freed)}.")
    # Refresh result
    if st.session_state.space_analysis_result:
        res = st.session_state.space_analysis_result
        res.top_folders = [f for f in res.top_folders if f.path != folder_path]
