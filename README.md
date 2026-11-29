# SedaGrid

SedaGrid is a local-first web application for building Turkish singing voice and speech forced-alignment datasets. It ingests vocal WAV recordings paired with Turkish song lyrics, performs word-safe audio segmentation (10–15 seconds), runs Turkish Grapheme-to-Phoneme (G2P) conversion via Montreal Forced Aligner (MFA), predicts initial word and phoneme timestamps via SOFA (Singing-Oriented Forced Aligner), provides a synchronized Praat-inspired multi-tier annotation editor, and exports validated training datasets in SOFA full-label (`wavs/*.wav`, `transcriptions.csv`) and Praat `.TextGrid` formats.

## Key Capabilities

- **Media & Lyrics Ingestion:** Upload `.wav` vocal recordings alongside pasted UTF-8 lyrics or `.txt` files. Original WAVs are stored unmodified and automatically normalized to mono 16-bit PCM WAV (`44100 Hz` default).
- **Turkish-Safe Text Normalization:** Explicit NFC Unicode normalization and Turkish case folding (`İ` ↔ `i`, `I` ↔ `ı`) with configurable apostrophe and hyphen preservation.
- **Word-Safe Segmentation (10–15s):** Splits long recordings only at inter-word boundaries, preferring silence/breath gaps and flagging continuous phrases exceeding the maximum duration for manual review.
- **Pluggable MFA G2P & SOFA Alignment:** Invokes MFA and SOFA through isolated subprocess adapters configured entirely via environment variables so pretrained checkpoints can be hot-swapped to custom Turkish checkpoints with zero code changes. Includes mock backends (`MFA_G2P_USE_MOCK=true`, `SOFA_USE_MOCK=true`) for offline development and automated testing.
- **Praat-Style Synchronized Editor:** Unified horizontal time axis locking Waveform, STFT Spectrogram, Word Tier, and Phoneme Tier with Web Audio API region/full playback, 60 FPS zoom/pan (`Ctrl+Wheel`, `Shift+Wheel`), atomic 5 ms clamped boundary dragging, inline label editing, split/merge actions, undo/redo (`Ctrl+Z`/`Ctrl+Y`), and immediate persistence (`Ctrl+S`).
- **Validated Dataset Exports:** Pre-export verification checks token count parity, strictly positive durations, timeline contiguity, and `<= 2 ms` drift against WAV length before packaging downloadable ZIP archives or directory exports.

## Repository Structure

```text
sedagrid/
├── .env.example
├── .gitattributes
├── .gitignore
├── docker-compose.yml
├── backend/
│   ├── alembic/
│   ├── app/
│   ├── tests/
│   ├── pyproject.toml
│   ├── docker-entrypoint.sh
│   └── Dockerfile
├── frontend/
│   ├── src/
│   ├── nginx.conf
│   ├── package.json
│   └── Dockerfile
├── models/
│   ├── mfa/
│   └── sofa/
└── storage/
    ├── uploads/
    ├── segments/
    └── exports/
```

## Direct WSL2 Local Execution (Recommended for Development)

Keep the repository, virtual environments, models, and audio workspace on the native Linux filesystem (for example `~/SedaGrid`), never under `/mnt/c/`.

### Prerequisites

- Python 3.11+
- Node.js 20+ and npm
- `ffmpeg` and `libsndfile1`
- Optional for real inference: isolated Conda environment for MFA (`mfa g2p`) and separate PyTorch environment + checkpoint for SOFA

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

For quick local exploration without MFA/SOFA models installed yet, set:

```env
MFA_G2P_USE_MOCK=true
SOFA_USE_MOCK=true
```

To use real MFA and SOFA models, place your files under `./models/mfa/` and `./models/sofa/` and set `MFA_CONDA_EXECUTABLE`, `MFA_CONDA_ENVIRONMENT_NAME`, `MFA_TURKISH_G2P_MODEL_PATH`, `SOFA_PYTHON_EXECUTABLE`, `SOFA_REPO_PATH`, `SOFA_CHECKPOINT_PATH`, and `SOFA_DICTIONARY_PATH` in `.env`.

### 2. Start the Backend (SQLite Default)

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -e "backend[dev]"
cd backend
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:application --reload --host 127.0.0.1 --port 8000
```

### 3. Start the Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

## Docker Compose Execution

Docker Compose packages PostgreSQL 16, the FastAPI backend (with `ffmpeg`, `libsndfile1`, and automatic Alembic migrations on startup), and the Nginx-served React frontend while mounting `./models` and `./storage` from the host.

### 1. Prepare Configuration and Directories

```bash
cp .env.example .env
mkdir -p models/mfa models/sofa storage/uploads storage/segments storage/exports
```

Update `POSTGRES_PASSWORD` (and optionally `MFA_G2P_USE_MOCK`, `SOFA_USE_MOCK`, `SOFA_CHECKPOINT_PATH`) in `.env` before starting.

### 2. Build and Launch

```bash
docker compose up --build
```

- Frontend UI (with `/api` reverse proxy): `http://localhost:5173`
- Backend OpenAPI docs: `http://localhost:8000/docs`

To stop containers while preserving PostgreSQL data, `./models`, and `./storage`:

```bash
docker compose down
```

## Standalone Native Binaries (Linux & Windows Releases)

Pre-built standalone binaries for Linux (`sedagrid-<version>-linux-x86_64.tar.gz`) and Windows (`sedagrid-<version>-windows-x86_64.zip`) are built automatically via GitHub Actions on every version tag (`v*.*.*`) and published to **GitHub Releases** alongside `SHA256SUMS.txt`.

Each release archive bundles the FastAPI backend, Alembic migrations, audio processing stack, and compiled React frontend into a self-contained directory. Extract the archive and run `./sedagrid` (Linux) or `sedagrid.exe` (Windows) to migrate the local SQLite database and open the app at `http://127.0.0.1:8000`.

Useful launcher flags:

```bash
./sedagrid --host 127.0.0.1 --port 8000
./sedagrid --no-browser
./sedagrid --check
```

### Building a Release Binary Locally

```bash
cd frontend && npm run build && cd ..
backend/.venv/bin/pip install -e "backend[packaging]"
backend/.venv/bin/python scripts/build_release_binary.py --version v0.1.0
```

### Publishing a GitHub Release

Push a semantic version tag (or trigger the **Release Native Binaries** workflow manually in GitHub Actions):

```bash
git tag v0.1.0
git push origin v0.1.0
```

## Verification Commands

```bash
cd backend && .venv/bin/pytest -v
cd backend && .venv/bin/ruff check . && .venv/bin/mypy app
cd frontend && npx tsc --noEmit && npm run build
```

## Editor Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Space` | Play or pause selected region (or full segment) |
| `Ctrl + Wheel` | Zoom timeline horizontally around cursor |
| `Shift + Wheel` | Pan timeline horizontally |
| Double-click interval | Edit word or phoneme label inline |
| Right-click interval | Play interval, split, merge, or mark `SP` / `AP` |
| `Ctrl + Z` / `Ctrl + Y` | Undo / redo annotation edits |
| `Ctrl + S` | Save segment annotations immediately |
