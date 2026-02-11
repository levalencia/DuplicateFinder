"""
DuplicateFinder — Streamlit Application
Main entry point with sidebar navigation and global state management.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure the project root is on sys.path so `src.*` imports resolve
# when Streamlit runs this file directly.
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import streamlit as st

# Must be first Streamlit call
st.set_page_config(
    page_title="DuplicateFinder",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

import logging
import sys
import os

# Ensure the project root is known
_project_root = str(Path(__file__).resolve().parent.parent)

# Configure logging with absolute path to handle potential CWD issues
log_file = os.path.join(_project_root, "scan.log")
handlers = [logging.StreamHandler(sys.stdout)]

try:
    # Try to add the file handler
    handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
except Exception as e:
    # If the file system is flaky (e.g. during large deletions on T9), 
    # we just fall back to terminal logging.
    print(f"Warning: Could not initialize file logging: {e}")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=handlers,
)
logger = logging.getLogger(__name__)

from src.views.dashboard_page import render_dashboard
from src.views.audio_page import render_audio_page
from src.views.image_page import render_image_page
from src.views.report_page import render_report_page
from src.views.space_page import render_space_page
from src.delete_manager import DeleteManager


# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    /* Global */
    .stApp {
        font-family: 'Inter', sans-serif;
    }

    /* Sidebar styling */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
        color: white;
    }
    section[data-testid="stSidebar"] .stMarkdown p,
    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2,
    section[data-testid="stSidebar"] .stMarkdown h3 {
        color: white !important;
    }

    /* Metric cards */
    div[data-testid="stMetric"] {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 16px;
        padding: 20px;
        color: white;
        box-shadow: 0 4px 15px rgba(102, 126, 234, 0.3);
    }
    div[data-testid="stMetric"] label {
        color: rgba(255,255,255,0.8) !important;
    }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] {
        color: white !important;
        font-weight: 700;
    }

    /* Button styling */
    .stButton > button {
        border-radius: 12px;
        font-weight: 600;
        transition: all 0.3s ease;
        border: none;
    }
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(0,0,0,0.2);
    }

    /* Image preview containers */
    .image-preview-card {
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        transition: transform 0.2s ease;
        background: white;
        margin-bottom: 12px;
    }
    .image-preview-card:hover {
        transform: scale(1.02);
    }

    /* Progress indicators */
    .stProgress > div > div {
        background: linear-gradient(90deg, #667eea, #764ba2);
        border-radius: 10px;
    }

    /* Delete button - red variant */
    .delete-btn button {
        background: linear-gradient(135deg, #e74c3c 0%, #c0392b 100%) !important;
        color: white !important;
    }

    /* Keep button - green variant */
    .keep-btn button {
        background: linear-gradient(135deg, #27ae60 0%, #2ecc71 100%) !important;
        color: white !important;
    }

    /* Status badges */
    .status-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 0.85em;
        font-weight: 600;
    }
    .status-scanning {
        background: #ffeaa7;
        color: #d35400;
    }
    .status-done {
        background: #a3e4d7;
        color: #1e8449;
    }

    /* Tab styling */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        font-weight: 500;
    }

    /* Expander */
    .streamlit-expanderHeader {
        font-weight: 600;
        font-size: 1.05em;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------
def init_session_state() -> None:
    defaults = {
        "audio_result": None,
        "image_phash_result": None,
        "image_clip_result": None,
        "delete_manager": DeleteManager(),
        "current_page": "🏠 Dashboard",
        "space_analysis_result": None,
        "scan_in_progress": False,
        "scan_status": "",
        "files_to_delete": set(),
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
def render_sidebar() -> str:
    with st.sidebar:
        st.markdown("# 🔍 DuplicateFinder")
        st.markdown("---")
        st.markdown("##### Navigation")

        pages = [
            "🏠 Dashboard",
            "🎵 Audio Duplicates",
            "🖼️ Image Duplicates",
            "💾 Space Analysis",
            "📊 Report",
        ]

        for page in pages:
            if st.button(
                page,
                key=f"nav_{page}",
                use_container_width=True,
                type="primary" if st.session_state.current_page == page else "secondary",
            ):
                st.session_state.current_page = page
                st.rerun()

        st.markdown("---")

        # Trash info
        dm: DeleteManager = st.session_state.delete_manager
        trash_size = dm.get_trash_size()
        if trash_size > 0:
            import humanize
            st.markdown(f"🗑️ **Trash:** {humanize.naturalsize(trash_size)}")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Undo Last", key="undo_trash", use_container_width=True):
                    restored, errors = dm.undo_last_batch()
                    if errors:
                        st.error(f"Errors: {', '.join(errors)}")
                    else:
                        st.success(f"Restored {restored} files")
                    st.rerun()
            with col2:
                if st.button("Empty Trash", key="empty_trash", use_container_width=True):
                    files_del, bytes_del = dm.empty_trash()
                    st.success(
                        f"Deleted {files_del} files, "
                        f"freed {humanize.naturalsize(bytes_del)}"
                    )
                    st.rerun()

        st.markdown("---")
        st.markdown(
            "<div style='text-align:center; opacity:0.5; font-size:0.8em'>"
            "Built with ❤️ and Streamlit</div>",
            unsafe_allow_html=True,
        )

    return st.session_state.current_page


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    init_session_state()
    page = render_sidebar()

    if page == "🏠 Dashboard":
        render_dashboard()
    elif page == "🎵 Audio Duplicates":
        render_audio_page()
    elif page == "🖼️ Image Duplicates":
        render_image_page()
    elif page == "📊 Report":
        render_report_page()
    elif page == "💾 Space Analysis":
        render_space_page()


if __name__ == "__main__":
    main()
