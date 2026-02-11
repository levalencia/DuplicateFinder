"""Report page — generate and download .txt duplicate reports."""

from __future__ import annotations

from datetime import datetime

import humanize
import streamlit as st

from src.models import ScanResult
from src.report import generate_report


def render_report_page() -> None:
    st.markdown("# 📊 Report")
    st.markdown("Generate a comprehensive `.txt` report of all scan results.")
    st.markdown("---")

    audio_result: ScanResult | None = st.session_state.get("audio_result")
    phash_result: ScanResult | None = st.session_state.get("image_phash_result")
    clip_result: ScanResult | None = st.session_state.get("image_clip_result")

    has_any = any([
        audio_result and audio_result.groups,
        phash_result and phash_result.groups,
        clip_result and clip_result.groups,
    ])

    if not has_any:
        st.info(
            "No scan results available. Run a scan from the **🏠 Dashboard** first.",
            icon="ℹ️",
        )
        return

    # --- Summary of what will be in the report ---
    st.markdown("### Results available for report:")

    if audio_result and audio_result.groups:
        st.markdown(
            f"- 🎵 **Audio**: {len(audio_result.groups):,} groups, "
            f"{audio_result.total_duplicates:,} duplicates, "
            f"savings: {humanize.naturalsize(audio_result.total_saveable_bytes)}"
        )

    if phash_result and phash_result.groups:
        st.markdown(
            f"- 🖼️ **Images (pHash)**: {len(phash_result.groups):,} groups, "
            f"{phash_result.total_duplicates:,} duplicates, "
            f"savings: {humanize.naturalsize(phash_result.total_saveable_bytes)}"
        )

    if clip_result and clip_result.groups:
        st.markdown(
            f"- 🤖 **Images (CLIP)**: {len(clip_result.groups):,} groups, "
            f"{clip_result.total_duplicates:,} similar images, "
            f"savings: {humanize.naturalsize(clip_result.total_saveable_bytes)}"
        )

    total_savings = sum(
        r.total_saveable_bytes
        for r in [audio_result, phash_result, clip_result]
        if r
    )
    st.markdown(f"### 💾 Total potential savings: **{humanize.naturalsize(total_savings)}**")

    st.markdown("---")

    # --- Generate and show report ---
    if st.button(
        "📝 Generate Report",
        key="generate_report",
        type="primary",
        use_container_width=True,
    ):
        with st.spinner("Generating report..."):
            report_text = generate_report(
                audio_result=audio_result,
                image_phash_result=phash_result,
                image_clip_result=clip_result,
            )

        st.session_state["report_text"] = report_text

    # Show report if generated
    report_text = st.session_state.get("report_text")
    if report_text:
        st.markdown("### 📄 Report Preview")
        st.text_area(
            "Report content:",
            value=report_text,
            height=400,
            key="report_preview",
        )

        # Download button
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"duplicate_report_{timestamp}.txt"

        st.download_button(
            label="⬇️ Download Report",
            data=report_text,
            file_name=filename,
            mime="text/plain",
            key="download_report",
            use_container_width=True,
        )

        # Save to T9 volume
        if st.button(
            f"💾 Save to /Volumes/T9/{filename}",
            key="save_report_t9",
            use_container_width=True,
        ):
            save_path = f"/Volumes/T9/{filename}"
            try:
                with open(save_path, "w") as f:
                    f.write(report_text)
                st.success(f"✅ Report saved to `{save_path}`")
            except Exception as e:
                st.error(f"Error saving report: {e}")
