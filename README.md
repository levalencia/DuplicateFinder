# 🔍 DuplicateFinder

Streamlit-based tool to find and manage duplicate audio files and similar images on external volumes.

## Features

- **Audio Duplicates**: Finds files with the same name + same size (ultra-fast, no content reading)
- **Image Duplicates (pHash)**: Perceptual hashing catches exact/near-exact duplicates
- **Image Similarity (CLIP)**: AI-powered semantic similarity finds "same scene, different angle" photos
- **Interactive UI**: Grid/list views with image thumbnails and side-by-side comparison
- **Preview Before Delete**: Visual gallery of files selected for deletion
- **Safe Deletion**: Files move to trash with undo support
- **Reports**: Generate downloadable `.txt` reports with space savings

## Quick Start

```bash
# Install dependencies
uv sync

# Run the app
uv run streamlit run src/app.py
```

## Tech Stack

- **Streamlit** — Interactive web UI
- **imagehash** — Perceptual hashing (pHash)
- **CLIP (ViT-L/14)** — AI image embeddings via `open-clip-torch`
- **FAISS** — Fast vector similarity search
- **Pillow + pillow-heif** — Image loading including HEIC

## Configuration

Scan directories are pre-configured for the T9 volume:
- **Audio**: `/Volumes/T9/Colecciones de Musica`
- **Images**: `/Volumes/T9/Luis/GooglePhotosMedia`, `VideosGOoglePhotos`, `fotos lucho`

You can enter custom directories in the Dashboard.

## Project Structure

```
src/
├── app.py                  # Main Streamlit entry point
├── models.py               # Data models (FileInfo, DuplicateGroup, ScanResult)
├── delete_manager.py       # Safe deletion with trash & undo
├── report.py               # .txt report generator
├── scanner/
│   ├── file_walker.py      # High-performance file walker (os.scandir)
│   ├── audio_scanner.py    # Audio duplicate detection (name+size)
│   └── image_scanner.py    # Image duplicate detection (pHash + CLIP)
└── pages/
    ├── dashboard_page.py   # Dashboard with scan controls
    ├── audio_page.py       # Audio duplicate review & management
    ├── image_page.py       # Image duplicate review with previews
    └── report_page.py      # Report generation & download
```
