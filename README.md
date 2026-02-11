# 🔍 DuplicateFinder

DuplicateFinder is a powerful, visual, and AI-enhanced tool designed to help you reclaim disk space on large external volumes. It goes beyond simple filename matching by using acoustic fingerprinting for audio and computer vision (CLIP) for images.

![Dashboard Preview](https://via.placeholder.com/800x400?text=DuplicateFinder+Dashboard) *Replace with a real screenshot*

## 🌟 Key Features

### 1. 🎵 Smart Audio Deduplication
- **⚡ Fast Strategy**: Matches files by exact name and size (perfect for direct copies).
- **🎼 Robust Strategy**: Uses **Chromaprint** acoustic fingerprinting. It decodes the audio and identifies duplicates even if they have different filenames, tags, or bitrates.
- **Persistent Cache**: Results are stored in a local SQLite database, allowing subsequent scans to run in seconds by only processing new files.

### 2. 🖼️ Visual Image Deduplication
- **⚡ pHash (Perceptual Hashing)**: Catches near-identical images (resized, recompressed, or minor color shifts).
- **🧠 AI Similarity (CLIP)**: Uses OpenAI's **CLIP (ViT-L/14)** model to find semantically similar images (e.g., different angles of the same scene).
- **Interactive Grid**: Review groups of similar images side-by-side with high-quality thumbnails.

### 3. 💾 Space Analysis
- **Top 100 Largest Files**: Instantly find the single biggest files on your drive.
- **Deepest Folder Heuristic**: Our custom algorithm identifies specific subfolders taking up the most space, intelligently filtering out "parent" containers to help you find the actual source of junk.

### 4. 🛡️ Safety & Workflow
- **Trash Manager**: Instead of permanent deletion, files are moved to a `.DuplicateFinderTrash` folder on the **same drive** (preventing slow drive-to-mac copies).
- **One-Click Undo**: Accidentally deleted something? Restore the last batch instantly.
- **Reporting**: Export your findings to comprehensive `.txt` reports with estimated space savings.

---

## 🏗️ Architecture

The project is built with modularity and performance in mind:

- **Frontend**: [Streamlit](https://streamlit.io/) provides a modern, reactive web UI.
- **Processing**: Python's `multiprocessing` is used for parallel audio decoding and image hashing.
- **Vector Search**: [FAISS](https://github.com/facebookresearch/faiss) handles lightning-fast similarity lookups for AI embeddings.
- **Database**: SQLite manages a `cache.db` to save fingerprints and embeddings, enabling incremental scanning.

---

## 🚀 Quick Start

### 1. Installation
This project uses `uv` for ultra-fast dependency management.

```bash
# Clone the repository
git clone https://github.com/yourusername/DuplicateFinder.git
cd DuplicateFinder

# Install dependencies
uv sync
```

### 2. Running the Application
```bash
uv run streamlit run src/app.py
```

*Note for External Drives (exFAT): If you encounter link issues with uv, use:*
`UV_LINK_MODE=copy uv run streamlit run src/app.py`

---

## 📝 Example Logs

The application provides detailed dual-logging (Terminal + `scan.log`):

```log
2026-02-11 15:20:00 [INFO] [Audio Scan] Found 12,450 candidates for fingerprinting.
2026-02-11 15:20:05 [INFO] [Audio Scan] Using cache for 11,200 files. Processing 1,250 new files...
2026-02-11 15:22:10 [INFO] [Audio Scan] Scan complete. Found 45 duplicate groups (115 files).
2026-02-11 15:47:38 [INFO] MOVED: /Volumes/T9/Music/Old/Track1.mp3 -> /Volumes/T9/.DuplicateFinderTrash/20260211_154737/Track1.mp3
```

---

## 🛠️ Tech Stack
- **Framework**: Streamlit
- **ML/AI**: open-clip-torch, FAISS, imagehash
- **Audio**: pyacoustid (Chromaprint)
- **Database**: SQLite
- **Utilities**: Humanize, Pillow, pillow-heif (HEIC support)

---

## 🤝 Contributing
Feel free to open issues or submit PRs! We are looking to add:
- Video duplicate detection
- Automatic tagging for "Best Quality" in each group

*Built with ❤️ to clean up messy external drives.*
