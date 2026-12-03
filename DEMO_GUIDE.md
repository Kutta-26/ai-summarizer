# AI Summarizer — Step-by-Step Demonstration Guide

This guide provides a repeatable, end-to-end demonstration sequence for the **AI Summarizer** platform. All UI labels, sample inputs, settings, and expected outputs match the implemented React frontend (`frontend/src/`) and FastAPI backend (`backend/app/`).

---

## Pre-Demo Environment Checklist

Choose one runtime mode before starting the demonstration:

### Option A: Local Development Servers
1. Ensure `.env` (or `backend/.env`) contains a valid `GROQ_API_KEY` (never open or display `.env` on screen during the demo).
2. Ensure `ffmpeg` is available on `PATH` (for video `.mp4`/`.mkv`/`.webm` audio extraction).
3. Start the backend from `backend/`:
   ```powershell
   cd backend
   ..\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
   ```
4. Start the frontend in a second terminal:
   ```powershell
   cd frontend
   npm run dev
   ```
5. Open `http://localhost:5173` in the browser and verify the navbar pill reads **Backend Connected** (green).
6. Keep `http://127.0.0.1:8000/docs` open in a second browser tab for API inspection.

### Option B: Docker Compose Stack
1. Ensure Docker Desktop is running and root `.env` contains `GROQ_API_KEY`.
2. Start the stack:
   ```bash
   docker compose up -d
   docker compose ps
   ```
3. Verify both `ai-summarizer-backend` and `ai-summarizer-frontend` report `healthy`.
4. Open `http://localhost:3000` (Frontend via Nginx) and `http://localhost:8000/docs` (Backend Swagger UI).

---

## Available Repository Sample Files

| Sample File (Repo Root) | Size | Content / Purpose |
| :--- | :--- | :--- |
| `document_a.txt` | 308 bytes | Short text on AI adoption across healthcare, finance, education, and manufacturing |
| `document_b.txt` | 310 bytes | Short text on cloud computing infrastructure and AI governance |
| `keypoints_test.txt` | 645 bytes | 3-paragraph overview of AI, NLP, and cloud computing |
| `compare_a.txt` | 265 bytes | Product A (SMB cloud AI platform, monthly subscription) |
| `compare_b.txt` | 299 bytes | Product B (Enterprise AI platform, annual pricing, real-time processing) |
| `voice_test.mp3` | ~196 KB | Speech-containing MP3 audio file for media pipeline demo |
| `test.wav` | ~156 KB | Silent/non-speech WAV test fixture (triggers Whisper no-speech HTTP 400 validation) |

> [!NOTE]
> No dedicated long (>2,000-word) sample document or sample `.mp4` video file is committed in the repository root. See Workflows 6 and 8 below for recommended inputs.

---

## Workflow 1 — Single-Document Summarization

- **UI Navigation:** Click the **Single Document** tab (`SingleSummarizer.jsx` → `POST /summarize`).
- **Sample Input:** `document_a.txt` (or any `.txt`, `.pdf`, or `.docx` file ≤ 10 MB and ≤ 60,000 characters).
- **Settings to Select:**
  - **Summary Length:** `Short` (or demonstrate switching between `Short`, `Medium`, `Long`).
  - **Output Format:** `Paragraph` (then optionally re-run with `Bullets` or `Table` to demonstrate format control).
  - **Executive Summary:** Unchecked (or check to demonstrate strategic leadership framing).
- **Action:** Drag-and-drop or click the upload dropzone to choose `document_a.txt`, then click **Generate Summary**.
- **Expected Successful Output:**
  - Button temporarily disables and shows **Processing with Groq LLM...** with a spinning loader.
  - A `Summary of document_a.txt` card appears with metadata badges (`<N> words`, `<N> characters`, `~1 min read`, `SHORT • PARAGRAPH`), **Copy**, and **Download** buttons.
  - Table format renders a formatted HTML `<table>`; Bullet format renders an HTML list.
- **Known Limitations / Dependencies:** Requires valid `GROQ_API_KEY` and internet access to Groq Cloud. Single-pass limit is 60,000 characters and 10 MB max upload size.

---

## Workflow 2 — Multi-Document Summarization

- **UI Navigation:** Click the **Multi-Document** tab (`MultiSummarizer.jsx` → `POST /summarize-multiple`).
- **Sample Input:** Select both `document_a.txt` and `document_b.txt`.
- **Settings to Select:**
  - **Summary Length:** `Medium`
  - **Output Format:** `Paragraph` (or `Bullets`)
  - **Executive Summary:** Checked (optional, creates an executive briefing across all documents).
- **Action:** Upload `document_a.txt` and `document_b.txt` (using multi-select or **+ Add More**), confirm `Selected Documents (2)` appears, and click **Summarize 2 Documents**.
- **Expected Successful Output:**
  - Button shows **Synthesizing 2 Documents...**.
  - Result card titled `Multi-Document Synthesis (2 documents)` with badge `SYNTHESIS • MEDIUM • PARAGRAPH`, combining AI industry adoption (`document_a.txt`) with cloud infrastructure and governance (`document_b.txt`).
- **Known Limitations / Dependencies:** Maximum 10 files per request, 10 MB per file, and 60,000 combined characters across all files.

---

## Workflow 3 — Key-Point Extraction

- **UI Navigation:** Click the **Key Points** tab (`KeyPointsTab.jsx` → `POST /key-points`).
- **Sample Input:** `keypoints_test.txt`.
- **Settings to Select:**
  - **Number of Key Points** slider: Set to `5` (configurable from `1` to `20`).
- **Action:** Upload `keypoints_test.txt` and click **Extract Key Points**.
- **Expected Successful Output:**
  - Button shows **Extracting Key Points...**.
  - Card titled `Extracted Key Points (5)` renders 5 numbered items in separate cards, each with an individual copy icon plus a **Copy All** button at the top right.
- **Known Limitations / Dependencies:** Accepts `.txt`, `.pdf`, `.docx` up to 10 MB and 60,000 characters.

---

## Workflow 4 — Comparative Summarization

- **UI Navigation:** Click the **Compare Documents** tab (`CompareTab.jsx` → `POST /compare`).
- **Sample Input:**
  - **Document A (Primary Source):** `compare_a.txt`
  - **Document B (Comparison Target):** `compare_b.txt`
- **Settings to Select:** None (fixed structured comparison layout).
- **Action:** Upload `compare_a.txt` into Document A and `compare_b.txt` into Document B, then click **Compare Both Documents**.
- **Expected Successful Output:**
  - Button shows **Analyzing Differences & Similarities...**.
  - Result card titled `Comparison: compare_a.txt vs compare_b.txt` with badge `DOCUMENT COMPARISON` and styled pill section headings:
    - `Document A Summary`
    - `Document B Summary`
    - `Similarities`
    - `Differences` (contrasting SMB/monthly pricing vs. Enterprise/annual pricing/real-time analytics)
    - `Unique Information in Document A`
    - `Unique Information in Document B`
    - `Overall Comparison`
  - *(Optional bonus demo)* Upload `compare_a.txt` in both slots to show the deterministic zero-token fast-path returning `None identified.` under Differences instantly.
- **Known Limitations / Dependencies:** Each document is capped at 10 MB and 60,000 characters.

---

## Workflow 5 — Update / Delta Summarization

- **UI Navigation:** Click the **Update Summary** tab (`UpdateSummaryTab.jsx` → `POST /update-summary`).
- **Sample Input:** No separate sample file exists in the repository; paste the following tested example strings (from `backend/app/api/summarize.py`):
  - **Previous Summary (Baseline Overview):**
    `Company Q1 reported 10% growth in revenue and launched Product X.`
  - **Current Content (New / Updated Document Text):**
    `Company Q2 reported 15% growth in revenue, launched Product Y, and deprecated Product X.`
- **Settings to Select:** None.
- **Action:** Click **Generate Update Summary**.
- **Expected Successful Output:**
  - Button shows **Comparing & Analyzing Updates...**.
  - Result card titled `Update & Delta Analysis` with badge `DELTA / CHANGE DETECTION` and structured pill sections:
    - `New Information` (Product Y launch)
    - `Changed Information` (revenue growth 10% → 15%, Q1 → Q2)
    - `Removed Information` (Product X deprecated)
    - `Unchanged Information`
    - `Overall Update`
- **Known Limitations / Dependencies:** Both textareas must be non-empty and ≤ 60,000 characters each.

---

## Workflow 6 — Hierarchical Summarization (Map-Reduce + Verification)

- **UI Navigation:** Click the **Hierarchical** tab (`HierarchicalSummarizer.jsx` → `POST /summarize-hierarchical`).
- **Sample Input:** No dedicated >2,000-word sample file is committed in the repository root. Use a user-supplied multi-page `.pdf`/`.docx`/`.txt` report (≤ 10 MB, ≤ 1,000,000 characters), or copy `README.md` / `TEST_REPORT.md` as a temporary `.txt` file for demonstration.
- **Settings to Select:**
  - **Final Summary Length:** `Medium`
  - **Output Format:** `Paragraph`
  - **Chunk Size** slider: `1000` or `2000` characters per section (UI slider range `1000`–`8000`, step `500`).
  - **Executive Summary:** Optional.
- **Action:** Upload the long document and click **Generate Hierarchical Summary**.
- **Expected Successful Output:**
  - Button shows **Processing Sections via Map-Reduce...**.
  - Renders:
    1. Master summary card with badge `MAP-REDUCE • <N> SECTIONS` (plus `(<K> REDUNDANT REMOVED)` if duplicates were filtered).
    2. **Contradiction Check** card showing `No contradictions detected` (or conflict count) and `Inspect Contradictions` toggle if conflicts exist.
    3. **Source Faithfulness Verification** card showing `HIGH / MODERATE / LOW (<score>%)`, supported/unsupported claim counts, and an **Inspect Claims** button.
    4. **Intermediate Section Summaries (`<N>`)** card with an **Inspect Sections** toggle displaying per-section summaries, `Importance: <X>%` badges, and redundancy tags.
- **Known Limitations / Dependencies:** Maximum 1,000,000 characters and 100 generated chunks per request (`chunk_size` too small on very large documents returns HTTP 400). Requires multiple Groq API calls (Map chunks + Reduce synthesis).

---

## Workflow 7 — Audio Summarization

- **UI Navigation:** Click the **Audio / Video** tab (`MediaSummarizer.jsx` → `POST /summarize-media`).
- **Sample Input:** `voice_test.mp3` (~196 KB, speech-containing MP3 in repository root).
- **Settings to Select:**
  - **Summary Length:** `Short` or `Medium`
  - **Output Format:** `Paragraph` or `Bullets`
  - **Executive Summary:** Unchecked
- **Action:** Click the upload box, choose `voice_test.mp3`, and click **Generate Summary**.
- **Expected Successful Output:**
  - Button shows **Processing Media...** (~5–15 seconds depending on whether the `small` Whisper model is already cached in memory/disk).
  - Result card titled `Media Summary: voice_test.mp3` with badge `AUDIO/VIDEO • SHORT • PARAGRAPH` summarizing the spoken audio content.
  - *(Optional negative demo)* Upload `test.wav` to show clean HTTP 400 validation (`"Whisper did not detect any speech in the media file."`).
- **Known Limitations / Dependencies:** First-ever request downloads the `faster-whisper` `small` model (~787 MB) if not already cached. CPU transcription scales with audio length; max file size is 10 MB.

---

## Workflow 8 — Video Summarization

- **UI Navigation:** Click the **Audio / Video** tab (`MediaSummarizer.jsx` → `POST /summarize-media`).
- **Sample Input:** **No sample video file (`.mp4`, `.mkv`, `.webm`, etc.) exists in the repository.** Prepare a short, speech-containing `.mp4` or `.webm` clip (< 10 MB, 10–30 seconds) beforehand if demonstrating video.
- **Settings to Select:**
  - **Summary Length:** `Short` or `Medium`
  - **Output Format:** `Bullets`
- **Action:** Select the `.mp4` file and click **Generate Summary**.
- **Expected Successful Output:**
  - Backend extracts a 16 kHz mono PCM `.wav` track via `ffmpeg`, transcribes it with `faster-whisper`, summarizes the transcript with Groq, and deletes both temporary files in `finally` blocks.
  - Result card titled `Media Summary: <filename>.mp4`.
- **Known Limitations / Dependencies:** Requires `ffmpeg` CLI on system `PATH` (in native Windows environments with Smart App Control blocking `ffmpeg.exe`, run inside Docker Desktop Linux containers instead).

---

## Workflow 9 — YouTube Summarization

- **UI Navigation:** Click the **YouTube Video** tab (`YouTubeSummarizer.jsx` → `POST /summarize-youtube`).
- **Sample Input:** A public YouTube video or Shorts URL that has English or translatable closed captions enabled (e.g., a short educational talk URL).
- **Settings to Select:**
  - **Summary Length:** `Medium`
  - **Output Format:** `Paragraph` or `Bullets`
  - **Executive Summary:** Optional
- **Action:** Paste the YouTube URL into the `YouTube Video URL` field and click **Summarize YouTube Video**.
- **Expected Successful Output:**
  - Button shows **Fetching Transcript & Summarizing...**.
  - Result card titled `YouTube Video Summary` with badge `TRANSCRIPT • MEDIUM • PARAGRAPH`.
- **Known Limitations / Dependencies:** Requires **unrestricted outbound internet access** (fails on SSL-inspected/firewall-restricted institutional networks) and requires the video to have public captions/subtitles (videos without captions return HTTP 400).

---

## Bonus Demo: Guardrails, Swagger API Docs & Standalone Verification

1. **Client & Server Validation (20 seconds):**
   - In **Single Document**, attempt to select a non-document file (e.g., `voice_test.mp3` or `.exe`) → immediate client-side validation error without hitting the API.
   - In **YouTube Video**, enter `https://example.com` → immediate client-side URL error.
2. **Swagger UI & Observability (30 seconds):**
   - Switch to `http://127.0.0.1:8000/docs`.
   - Expand `GET /health` → **Try it out** → **Execute**.
   - Point out `200 OK`, `X-Process-Time`, `X-Request-ID`, and security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`).
   - Show that `POST /check-faithfulness` and `POST /check-contradictions` are also exposed directly in Swagger UI alongside their automatic integration inside `/summarize-hierarchical`.
