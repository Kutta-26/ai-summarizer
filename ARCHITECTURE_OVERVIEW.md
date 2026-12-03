# AI Summarizer — Architecture Overview

This document describes the implemented architecture of **AI Summarizer** based strictly on the source code in `backend/`, `frontend/`, and `docker-compose.yml`.

---

## 1. Component Overview

### 1.1 Frontend (`frontend/src/`)
- **Framework:** React 18 (`react` ^18.3.1), built with Vite 5 (`vite` ^5.4.14), styled with custom CSS (`frontend/src/index.css`) and `lucide-react` icons.
- **Root Shell (`frontend/src/App.jsx`):**
  - Manages `activeTab` across 8 workflow views: `single` (`SingleSummarizer.jsx`), `keypoints` (`KeyPointsTab.jsx`), `multi` (`MultiSummarizer.jsx`), `compare` (`CompareTab.jsx`), `media` (`MediaSummarizer.jsx`), `update` (`UpdateSummaryTab.jsx`), `hierarchical` (`HierarchicalSummarizer.jsx`), and `youtube` (`YouTubeSummarizer.jsx`).
  - Runs an initial and 15-second periodic `checkBackendHealth()` poll (`GET /health` with a 3,000 ms `AbortController` timeout), updating the `Navbar.jsx` status pill (**Backend Connected** / **Backend Offline**) and displaying `.backend-offline-banner` when unreachable.
- **Shared UI Components:**
  - `FileUpload.jsx`: Drag-and-drop and click-to-browse uploader enforcing client-side 0-byte checks, `maxSizeBytes` (10 MB), and extension filtering before upload.
  - `SummaryResult.jsx`: Renders generated markdown summaries, computes word count / character count / reading time, parses markdown tables into HTML `<table>`, converts `#` headers and comparison/delta section labels into `.section-title-pill` headings, and provides **Copy** and **Download (.txt)** actions.
- **API Client (`frontend/src/services/api.js`):**
  - Uses `VITE_API_BASE_URL` (defaulting to `http://127.0.0.1:8000`).
  - Exports 11 functions: `checkBackendHealth`, `summarizeDocument`, `extractKeyPoints`, `summarizeMultipleDocuments`, `compareDocuments`, `summarizeMedia`, `updateSummary`, `summarizeHierarchical`, `summarizeYouTube`, `checkFaithfulness`, and `checkContradictions`.
  - Note: `checkFaithfulness` and `checkContradictions` are exported in `api.js` and exposed as backend endpoints; in the UI, faithfulness and contradiction checks are surfaced automatically inside `HierarchicalSummarizer.jsx` rather than as standalone navigation tabs.

### 1.2 Backend (`backend/`)
- **Entrypoint (`backend/main.py`):**
  - Initializes `FastAPI` (`title="AI Summarizer API"`, `version="1.0.0"`, `openapi_version="3.0.3"`) with an `@asynccontextmanager` `lifespan(app)` handler:
    - **Startup:** Calls `cleanup_orphaned_uploads()` to delete files in `UPLOAD_DIR` older than 3,600 seconds.
    - **Shutdown:** Calls `groq_service.close_groq_client()` to close the persistent `httpx` connection pool.
  - Registers HTTP middleware `record_process_time`, `CORSMiddleware`, `summarize_router`, `GET /` (`home`), `GET /health` (`health`), and `custom_openapi()` (normalizing binary upload fields to OpenAPI 3.0.3 `format: binary`).
- **Configuration (`backend/app/core/config.py`):**
  - Loads `.env` in order: project root `.env` (`_root_dir / ".env"`), `backend/.env` (`_base_dir / ".env"`), and process environment.
  - Exposes `GROQ_API_KEY`, `GROQ_MODEL` (default `openai/gpt-oss-20b`), `MAX_FILE_SIZE` (default `10485760`), `REQUEST_TIMEOUT` (default `60.0`), `WHISPER_MODEL_SIZE` (default `small`), `WHISPER_CACHE_DIR` (default `None`), `UPLOAD_DIR` (`backend/uploads`), and `CORS_ORIGINS`.
  - Additional runtime env vars: `HIERARCHICAL_MAX_WORKERS` (default `2`, valid range `1–4` in `groq_service.py`) and `LOG_LEVEL` (default `INFO` in `logging_config.py`).
- **Route Layer (`backend/app/api/summarize.py`) & Schemas (`backend/app/schemas/summarize.py`):**
  - Defines 10 `POST` routes on `router`: `/summarize`, `/summarize-multiple`, `/key-points`, `/compare`, `/summarize-media`, `/update-summary`, `/summarize-hierarchical`, `/summarize-youtube`, `/check-faithfulness`, and `/check-contradictions`.
  - Validates requests via Pydantic models (`SummaryResponse`, `KeyPointsResponse`, `HierarchicalSummaryResponse`, `FaithfulnessResult`, `ContradictionResult`, `ErrorResponse`).
- **Services (`backend/app/services/`):**
  - `file_service.py`: `extract_text`, `extract_txt` (`utf-8` → `latin-1` → `replace`), `extract_pdf` (PyMuPDF `fitz.open(stream=pdf_bytes, filetype="pdf")`), `extract_docx` (`python-docx` paragraphs + tables).
  - `groq_service.py`: `get_groq_client`, `close_groq_client`, `_call_groq_chat` (retry/backoff), `summarize_text`, `extract_key_points`, `compare_documents`, `update_summary`, `chunk_text`, `summarize_chunk`, `synthesize_intermediate_batch`, `hierarchical_summarize`, `check_ambiguous_contradictions_llm`.
  - `media_service.py`: `validate_media_file`, `_ensure_whisper_audio_backend`, `get_whisper_model`, `extract_audio`, `transcribe_audio`, `transcribe_media`.
  - `youtube_service.py`: `extract_video_id`, `fetch_youtube_transcript`.
  - `importance_service.py`: `detect_signals`, `score_importance` (heuristic signals: findings, decisions, metrics, actions, risks, conclusion).
  - `redundancy_service.py`: `compute_deterministic_similarity`, `detect_and_filter_redundancy`, `filter_synthesis_sections`.
  - `faithfulness_service.py`: `check_faithfulness` (claim extraction, evidence alignment, number/date/entity verification, optional bounded LLM verification).
  - `contradiction_service.py`: `check_contradictions` (numerical, percentage, temporal, entity, and antonym/negation conflict detection, plus optional `check_ambiguous_contradictions_llm`).

---

## 2. Text-Based Request Flow (`POST /summarize` & Hierarchical Flow)

### 2.1 Single-Document Request Trace (`POST /summarize`)
1. **Frontend:** `SingleSummarizer.jsx` validates non-null file and calls `summarizeDocument({ file, length, format, executive })` in `frontend/src/services/api.js`, which sends a `multipart/form-data` `POST` to `${API_BASE_URL}/summarize`.
2. **Middleware (`backend/main.py`):** `record_process_time` generates (or propagates) an 8-char hex `X-Request-ID` (`uuid.uuid4().hex[:8]`), binds it to `request_id_ctx` (`contextvars`), and starts `time.perf_counter()`.
3. **Validation & Streaming Save (`backend/app/api/summarize.py`):**
   - `validate_file(file)` rejects null bytes (`\0`, `%00`), CRLF (`\r`, `\n`, `%0d`, `%0a`), empty names, and extensions outside `{".txt", ".pdf", ".docx"}` with HTTP `400`.
   - `save_uploaded_file(file)` writes a UUID-prefixed file under `UPLOAD_DIR` in 1 MB chunks, raising HTTP `413` if cumulative bytes exceed `MAX_FILE_SIZE` (10 MB) and HTTP `400` if `total_size == 0`.
4. **Extraction (`backend/app/services/file_service.py`):**
   - `extract_text(file_path)` dispatches to `extract_txt`, `extract_pdf`, or `extract_docx`. `extract_pdf` reads bytes into memory before `fitz.open(stream=..., filetype="pdf")` to prevent Windows file-handle locks on corrupt PDFs, and checks `document.is_encrypted`.
5. **LLM Synthesis (`backend/app/services/groq_service.py`):**
   - `summarize_text(...)` enforces non-empty text, `len(text) <= 60000`, and valid `length`/`format` literals, then builds system/user messages and calls `_call_groq_chat(..., temperature=0.3, operation="summarization")`.
   - `get_groq_client()` lazily builds a singleton `Groq` client backed by `httpx.Client` with connection pooling (`max_keepalive_connections=10`, `max_connections=20`), granular `httpx.Timeout`, and `ssl.create_default_context()` augmented with custom CA certs if present (`/app/certs/sophos-ca.pem`, `docker/certs/sophos-ca.pem`, `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`).
   - `_call_groq_chat` retries transient failures up to 3 attempts with exponential backoff (`1.5s` base, capped at `10.0s`, or `Retry-After` bounded `0.1s`–`15.0s`).
6. **Cleanup & Response:**
   - The `finally:` block in `summarize()` deletes the temporary file in `UPLOAD_DIR`.
   - Returns `SummaryResponse(summary=summary)`.
   - `record_process_time` attaches `X-Process-Time`, `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`, and resets `request_id_ctx`.

### 2.2 Hierarchical Map-Reduce Flow (`POST /summarize-hierarchical`)
- `summarize_hierarchical_endpoint` calls `groq_service.hierarchical_summarize(text, chunk_size, length, format, executive)`:
  1. Enforces `len(text) <= 1,000,000`, `500 <= chunk_size <= 20000`, and `len(chunks) <= 100`.
  2. **Split:** `chunk_text()` splits on blank lines while respecting markdown/numbered/uppercase headings (`is_heading`) and sentence/word boundaries.
  3. **Map:** Dispatches `score_importance()` + `summarize_chunk()` concurrently via `ThreadPoolExecutor(max_workers=min(HIERARCHICAL_MAX_WORKERS, total_chunks))` (default `2`, clamped `1..4`), using a shared per-run `rate_limit_state` cooldown gate on `429 RateLimitError` and cancelling pending futures on failure.
  4. **Filter:** `detect_and_filter_redundancy(..., threshold=0.80, use_llm=False)` flags near-duplicate sections and retains higher-quality ones via `filter_synthesis_sections()`.
  5. **Reduce:** If `len(synthesis_sections) > 6`, batches of 4 are condensed first via `synthesize_intermediate_batch()`, then synthesized into `final_summary`.
  6. **Verify:** Runs `check_faithfulness(..., use_llm=False)` and `check_contradictions(..., use_llm=False)` against the full source `text`, returning `HierarchicalSummaryResponse`.

---

## 3. Media Request Flow (`POST /summarize-media`) & YouTube Integration

### 3.1 Audio / Video Pipeline (`POST /summarize-media`)
1. **Frontend:** `MediaSummarizer.jsx` checks MIME type (`audio/*` or `video/*`), non-zero size, and `<= 10 MB`, then sends `FormData` via `summarizeMedia()`.
2. **Route & Validation (`backend/app/api/summarize.py`):**
   - `summarize_media()` calls `media_service.validate_media_file(file.filename)` checking null bytes, CRLF, and `ALLOWED_MEDIA_EXTENSIONS` (`{".mp3", ".wav", ".m4a", ".mp4", ".mkv", ".mov", ".webm", ".avi", ".flac", ".ogg"}`).
   - `save_uploaded_file(file)` streams the upload to `UPLOAD_DIR` with the 10 MB byte cap.
3. **Media Transcription (`backend/app/services/media_service.py`):**
   - `transcribe_media(media_path)` checks the file extension:
     - **Video (`.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`):** Calls `extract_audio(media_path)`, which creates a closed temporary `.wav` path via `tempfile.NamedTemporaryFile(suffix=".wav", delete=False)` and runs `subprocess.run(["ffmpeg", "-y", "-i", media_path, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", audio_path], timeout=120)`.
     - **Audio (`.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`):** Passes `media_path` directly to `transcribe_audio()`.
   - `transcribe_audio(audio_path)` calls `get_whisper_model()`, which:
     - Calls `_ensure_whisper_audio_backend()`: tries `import av`; if blocked/unavailable (e.g., Windows Smart App Control), stubs `av` in `sys.modules` and monkey-patches `faster_whisper.audio.decode_audio` and `faster_whisper.transcribe.decode_audio` to decode audio via `ffmpeg` CLI into 16 kHz float32 NumPy arrays.
     - Lazy-loads `WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8", download_root=WHISPER_CACHE_DIR)`.
   - Runs `model.transcribe(audio_path, beam_size=5, vad_filter=True)`. If no speech text is produced, raises `ValueError("Whisper did not detect any speech in the media file.")` (mapped to HTTP `400`).
   - The `finally:` block in `transcribe_media` deletes any extracted temporary `.wav`.
4. **LLM Summarization & Cleanup:**
   - `summarize_media()` passes `transcript` to `groq_service.summarize_text(...)`, returns `SummaryResponse`, and deletes the uploaded `media_path` in `finally:`.

### 3.2 YouTube Transcript Pipeline (`POST /summarize-youtube`)
- `summarize_youtube_endpoint()` validates non-empty `url` and calls `youtube_service.fetch_youtube_transcript(url)`:
  1. `extract_video_id(url)` matches 11-character IDs across `youtube.com/watch`, `youtu.be/`, `/embed/`, `/v/`, `/shorts/`, or raw 11-char IDs.
  2. Queries `YouTubeTranscriptApi().fetch(video_id, languages=["en", "en-US", "en-GB"])` with fallback to `api.list(video_id)` and `.translate("en").fetch()`.
  3. Strips bracketed sound tags (e.g., `[Music]`) via regex and normalizes whitespace.
  4. Summarizes the cleaned transcript using `groq_service.summarize_text(...)`.

---

## 4. Logging, Request IDs & Observability

- Implemented in `backend/app/core/logging_config.py` and `backend/main.py`:
  - `request_id_ctx` (`contextvars.ContextVar`) holds the active request's 8-character `X-Request-ID`.
  - `RequestIdFilter` injects `[<req_id>] ` into every log record emitted under the `ai_summarizer` logger hierarchy (`ai_summarizer.http`, `ai_summarizer.api`, `ai_summarizer.file`, `ai_summarizer.groq`, `ai_summarizer.media`, `ai_summarizer.importance`, `ai_summarizer.redundancy`, `ai_summarizer.faithfulness`, `ai_summarizer.contradiction`).
  - `sanitize_filename()` strips directory paths and ASCII control characters (`\r`, `\n`, `\x00-\x1f`, `\x7f-\x9f`) before logging filenames.
  - Every HTTP response carries `X-Process-Time` (seconds to 4 decimals) and `X-Request-ID`, both exposed to browser JavaScript via `CORSMiddleware(..., expose_headers=["X-Process-Time", "X-Request-ID"])`.

---

## 5. Docker Services, Ports & Persistent Volumes (`docker-compose.yml`)

| Service | Container Name | Base / Build | Ports | Volumes / Mounts | Healthcheck |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `backend` | `ai-summarizer-backend` | `backend/Dockerfile` (`python:3.11-slim` + `ffmpeg` + `curl`) | `8000:8000` | `backend_uploads:/app/uploads`, `whisper_cache:/root/.cache/huggingface`, `./docker/certs:/app/certs:ro` | `curl -f http://localhost:8000/health` (30s interval) |
| `frontend` | `ai-summarizer-frontend` | `frontend/Dockerfile` (`node:20-alpine` build → `nginx:alpine` + `frontend/nginx.conf`) | `3000:80` | None (static assets baked into `/usr/share/nginx/html`) | `wget --quiet --tries=1 --spider http://127.0.0.1:80/` (30s interval) |

- Bridge network: `summarizer-net`.
- Frontend build arg `VITE_API_BASE_URL` defaults to `http://localhost:8000` in `docker-compose.yml`.

---

## 6. External Dependencies

- **Groq Cloud API:** Required for all LLM summarization, key-points, comparison, delta updates, Map-Reduce chunks, and optional `use_llm` checks (`groq==1.6.0`, `httpx==0.28.1`).
- **HuggingFace Hub:** Downloads `Systran/faster-whisper-small` weights (~787 MB) on first speech transcription if not already present in `WHISPER_CACHE_DIR` / `whisper_cache`.
- **YouTube (`youtube-transcript-api==1.2.4`):** Fetches closed captions from YouTube over HTTPS.
- **System Binaries:** `ffmpeg` CLI on `PATH` for video audio extraction (and fallback audio decoding when PyAV is blocked).

---

## 7. Error-Handling Points

- **Route validation (`summarize.py`):** Returns HTTP `400` on unsupported extensions, null bytes/CRLF in filenames, empty/whitespace files, unreadable/encrypted PDFs, >60k single-pass char limits, silent media, disabled YouTube captions, or out-of-bounds `number_of_points` (`1–20`) / `chunk_size` (`500–20000`); returns HTTP `413` on uploads > `MAX_FILE_SIZE`; FastAPI/Pydantic returns HTTP `422` on missing required fields or invalid literals.
- **Groq Error Mapping (`_handle_groq_exception`):** Maps `RateLimitError`, `APITimeoutError`, `APIConnectionError`, `AuthenticationError`, `BadRequestError`, `NotFoundError`, `PermissionDeniedError`, and 5xx errors into sanitized `RuntimeError` messages (HTTP `500`), redacting `gsk_...` keys and `Bearer ...` tokens.
- **Frontend Error Normalization (`api.js`):** Parses string or array `detail` payloads from FastAPI JSON errors and catches `fetch` `TypeError`s to display a backend-unreachable alert.

---

## 8. Security Considerations

- **Secrets:** `GROQ_API_KEY` is loaded from `.env`/environment, excluded via `.gitignore`/`.dockerignore`, verified in CI (`security-audit`), and scrubbed from error strings (`[REDACTED_API_KEY]`).
- **Upload & Path Safety:** Files are written to `UPLOAD_DIR` using `uuid.uuid4()` filenames (never user-supplied paths), validated in 1 MB streaming chunks, and removed in `finally:` blocks (plus 1-hour orphan cleanup on startup).
- **Subprocess Safety:** `ffmpeg` is invoked with argument lists (`subprocess.run([...])`, never `shell=True`) and a 120-second timeout; stderr is truncated/logged without leaking full host paths to clients.
- **HTTP Security Headers:** Backend middleware sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`. Nginx sets `server_tokens off;`, `nosniff`, `SAMEORIGIN`, `X-XSS-Protection`, and `Referrer-Policy` on both SPA routes and cached static assets.

---

## 9. Known Limitations

1. **No Scanned-PDF OCR:** `extract_pdf()` uses PyMuPDF text extraction (`page.get_text()`), so image-only scanned PDFs without embedded text return HTTP `400` (`"No readable text was found in the uploaded file."`).
2. **Synchronous Long-Running Requests:** Media transcription and large Map-Reduce jobs execute synchronously inside HTTP request handlers (FastAPI runs sync `def` endpoints in the threadpool, but there is no background job queue or progress WebSocket).
3. **10 MB & Single-Pass Context Caps:** Files > 10 MB are rejected with HTTP `413`; single-pass endpoints enforce a 60,000-character limit; hierarchical mode caps inputs at 1,000,000 characters and 100 sections.
4. **YouTube Network & Caption Dependency:** Fails if a video has no public captions or if outbound HTTPS to YouTube is blocked/intercepted by institutional proxies.
5. **CPU Whisper Latency & Host App Control:** CPU INT8 transcription takes several seconds even on short clips, and native Windows hosts with strict Smart App Control may block local `ffmpeg.exe` and `pymupdf/_mupdf.pyd` execution (mitigated by running in Docker Linux containers).
6. **No Built-In Auth / Multi-Tenancy:** Endpoints are unauthenticated; intended for local, demo, or internal single-tenant deployments unless fronted by an auth gateway.
7. **Docker Container Privileges & Port Binding:** `docker-compose.yml` binds `8000:8000` and `3000:80` to `0.0.0.0`, and `backend/Dockerfile` runs as `root` (`uid=0`); tighten to `127.0.0.1` bindings and a non-root `USER` before shared/production exposure.
