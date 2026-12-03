# AI Summarizer — Technical Viva Q&A

This document provides **30 concise technical questions and answers** grounded directly in the `AI Summarizer` source code (`backend/` and `frontend/`), grouped across the 10 core evaluation topics.

---

## 1. Project Objective and Requirements

**Q1. What problem does AI Summarizer solve?**  
It solves multi-modal information overload by converting `.txt`, `.pdf`, `.docx` documents, audio/video recordings, and YouTube captions into length- and format-controlled summaries, key takeaways, comparisons, delta updates, and verified Map-Reduce syntheses.

**Q2. Which core workflows are exposed in the React UI vs. the REST API?**  
The React UI (`frontend/src/App.jsx`) provides 8 tabs: Single Document, Key Points, Multi-Document, Compare Documents, Audio / Video, Update Summary, Hierarchical, and YouTube Video. The FastAPI backend exposes 12 endpoints (`/` and `/health` plus 10 `POST` endpoints), including standalone `/check-faithfulness` and `/check-contradictions` routes whose engines also run automatically inside `/summarize-hierarchical`.

**Q3. How does the application guard against hallucination in long-document summaries?**  
The hierarchical pipeline (`hierarchical_summarize` in `backend/app/services/groq_service.py`) combines prompt grounding rules with automated post-generation verification: `faithfulness_service.check_faithfulness` (claim extraction + source evidence matching) and `contradiction_service.check_contradictions` (numerical, percentage, temporal, entity, and polarity conflict detection).

---

## 2. Frontend Architecture

**Q4. How is the frontend structured and how does it handle backend connectivity?**  
`App.jsx` renders `Navbar.jsx`, an offline warning banner, 8 tab buttons, and the active tab component. On mount and every 15 seconds (`setInterval`), `App.jsx` calls `checkBackendHealth()` in `frontend/src/services/api.js`, which pings `GET /health` with a 3-second `AbortController` timeout.

**Q5. How does the frontend prevent duplicate submissions and API token waste?**  
Every tab component tracks an `isLoading` boolean state, disables the submit button (`disabled={isLoading || ...}`) and form controls while an API call is in flight, and returns early in `handleSubmit` if `isLoading` is already `true`.

**Q6. How are structured responses (tables, section headers, key points) rendered in the UI?**  
`SummaryResult.jsx` splits markdown output by `\n\n`, converts pipe-delimited markdown tables into semantic `<table>` elements, turns `#` headings and comparison/delta section titles (like `New Information`, `Similarities`, `Differences`) into `.section-title-pill` headings, and adds word count, character count, read time, **Copy**, and **Download** buttons. `KeyPointsTab.jsx` renders numbered cards with per-point copy buttons.

---

## 3. FastAPI and REST APIs

**Q7. How is the FastAPI application initialized and shut down?**  
`backend/main.py` uses an `@asynccontextmanager` `lifespan(app)` context manager. On startup it calls `cleanup_orphaned_uploads()` to delete files in `UPLOAD_DIR` older than 1 hour; on shutdown it calls `close_groq_client()` to close the persistent `httpx` connection pool.

**Q8. Why does `backend/main.py` define a `custom_openapi()` function?**  
`custom_openapi()` forces `openapi_version = "3.0.3"` and runs `_enforce_binary_field()` across upload schemas (`/summarize`, `/summarize-multiple`, `/key-points`, `/compare`, `/summarize-hierarchical`, `/summarize-media`, `/check-faithfulness`, `/check-contradictions`) so Swagger UI renders proper binary file-upload widgets instead of raw `contentMediaType` schemas.

**Q9. How does CORS work between the frontend and backend?**  
`CORSMiddleware` in `backend/main.py` reads `CORS_ORIGINS` from `config.py`, sets `allow_credentials=False` automatically if `"*"` is present, and explicitly sets `expose_headers=["X-Process-Time", "X-Request-ID"]` so browser JavaScript can read custom observability headers.

---

## 4. LLM / Groq Integration

**Q10. How is the Groq client configured for performance and TLS compatibility?**  
`get_groq_client()` in `backend/app/services/groq_service.py` lazily creates a singleton `Groq` client using an `httpx.Client` connection pool (`max_keepalive_connections=10`, `max_connections=20`), granular timeouts (`connect <= 10s`, `read = REQUEST_TIMEOUT`, `write <= 10s`, `pool = 5s`), and `ssl.create_default_context()` augmented with optional CA bundles (`SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `/app/certs/sophos-ca.pem`, `docker/certs/sophos-ca.pem`).

**Q11. How are transient Groq failures handled?**  
`_call_groq_chat()` in `groq_service.py` sets `max_retries=0` on the SDK client and centralizes retries in a 3-attempt loop with exponential backoff (`1.5s` base delay, doubled up to `10.0s`). It retries transient errors (`RateLimitError`, `APITimeoutError`, `APIConnectionError`, `InternalServerError`, HTTP `500/502/503/504`, and `httpx` transport errors), honors `Retry-After` headers (bounded `0.1s`–`15.0s`), and fails fast without retrying permanent client errors (`AuthenticationError`, `BadRequestError`, `NotFoundError`, `PermissionDeniedError`).

**Q12. How do `/compare` and `/update-summary` avoid unnecessary LLM calls?**  
Both `compare_documents()` and `update_summary()` include a deterministic fast-path: if the stripped input texts are identical (`text_a.strip() == text_b.strip()` or `previous_summary.strip() == current_text.strip()`), they immediately return a structured zero-difference report without spending Groq API tokens.

---

## 5. Document Extraction and File Validation

**Q13. How does `file_service.py` extract text from `.txt`, `.pdf`, and `.docx` files?**  
`extract_text()` dispatches by extension: `extract_txt()` tries `utf-8`, falls back to `latin-1`, and finally `utf-8` with `errors="replace"`; `extract_pdf()` uses PyMuPDF (`fitz`) and rejects encrypted PDFs (`document.is_encrypted`); `extract_docx()` uses `python-docx` to extract both paragraphs and table rows (joining cells with `" | "`).

**Q14. Why does `extract_pdf()` read PDF bytes into memory before calling `fitz.open()`?**  
Reading the file into `pdf_bytes` inside a `with open(file_path, "rb")` block and passing `stream=pdf_bytes, filetype="pdf"` guarantees the OS file handle closes immediately—preventing Windows `PermissionError: [WinError 32]` when `finally:` unlinks a corrupted PDF.

**Q15. How are uploaded documents validated before processing?**  
`validate_file()` in `backend/app/api/summarize.py` rejects filenames containing null bytes (`\0`, `%00`) or CRLF sequences (`\r`, `\n`, `%0d`, `%0a`), strips directory paths via `os.path.basename`, and checks extensions against `{".txt", ".pdf", ".docx"}` (returning HTTP `400`).

---

## 6. Audio / Video Processing and Whisper

**Q16. How does the media pipeline work end-to-end?**  
`POST /summarize-media` validates the extension against `ALLOWED_MEDIA_EXTENSIONS` and streams the upload to disk (≤ 10 MB). `transcribe_media()` in `media_service.py` branches by type: video files (`.mp4`, `.mkv`, `.mov`, `.webm`, `.avi`) are first converted by `ffmpeg` into a 16 kHz mono 16-bit PCM `.wav` track (`extract_audio()` with a 120s timeout), while audio files (`.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`) go straight to `transcribe_audio()`. Lazy-loaded `faster-whisper` (`small`, `cpu`, `int8`, `vad_filter=True`) produces the transcript, temporary files are unlinked in `finally:` blocks, and `summarize_text()` generates the final summary via Groq.

**Q17. Why is the Whisper model lazy-loaded instead of loaded at startup?**  
`get_whisper_model()` keeps `_whisper_model` as `None` until the first transcription request so server startup stays fast (~1–2 seconds), health checks pass immediately, and non-media workloads do not consume Whisper memory or trigger a ~787 MB model download.

**Q18. How does `media_service.py` handle Windows environments where PyAV (`av`) is blocked?**  
`_ensure_whisper_audio_backend()` tries `import av`; if it fails (such as under Windows Smart App Control), it injects a minimal `av` stub into `sys.modules` and replaces `faster_whisper`'s `decode_audio` with a subprocess call to `ffmpeg` outputting 16 kHz mono float32 waveforms.

---

## 7. Hierarchical Summarization

**Q19. Why is hierarchical summarization useful for long documents?**  
LLMs have finite context windows and token-per-minute limits, and single-pass prompts on very long texts degrade recall ("lost in the middle"). Hierarchical Map-Reduce (`hierarchical_summarize()`) splits long documents (up to 1,000,000 characters) into structure-aware chunks, summarizes each section concurrently (`ThreadPoolExecutor` with `HIERARCHICAL_MAX_WORKERS`, default `2`, clamped `1..4`, plus a shared per-run cooldown gate), filters redundant sections, optionally performs Tier-2 batch consolidation (> 6 sections), and reduces them into a cohesive master summary—avoiding context overflow while exposing section-level traceability.

**Q20. How does `chunk_text()` avoid cutting sentences or sections awkwardly?**  
`chunk_text()` splits on paragraph boundaries (`\n\s*\n`), closes the current chunk early when a new heading (`is_heading()`) appears after ≥ 40% fill, and falls back to sentence-boundary splitting (`(?<=[.!?])\s+`) and word-boundary splitting only when a single paragraph exceeds `chunk_size`.

**Q21. What are Phases 1–4 inside the hierarchical pipeline?**  
Phase 1 (`importance_service.score_importance`) scores each section (`0.0–1.0`) for findings, decisions, metrics, actions, risks, and conclusions; Phase 2 (`redundancy_service.detect_and_filter_redundancy`) suppresses near-duplicates (`threshold=0.80`) while keeping higher-quality sections; Phase 3 (`faithfulness_service.check_faithfulness`) validates claims against the source; Phase 4 (`contradiction_service.check_contradictions`) flags numerical, percentage, temporal, entity, and antonym/negation conflicts.

---

## 8. Security and Resource Limits

**Q22. How do file size and content limits protect the service?**  
`save_uploaded_file()` reads uploads in 1 MB chunks and aborts immediately with HTTP `413` if cumulative bytes exceed `MAX_FILE_SIZE` (10 MB), preventing RAM and disk exhaustion before full buffering. Content limits further protect CPU and LLM quotas: single-pass endpoints cap text at 60,000 characters, `/summarize-multiple` caps batches at 10 files and 60,000 combined characters, `/check-faithfulness` and `/check-contradictions` cap `summary_text` at 60,000 and `source_text` at 100,000 characters, and `/summarize-hierarchical` caps documents at 1,000,000 characters and 100 chunks.

**Q23. How are API keys and internal filesystem paths protected from leaking?**  
Secrets stay in `.env` (git-ignored and docker-ignored). `_handle_groq_exception()` scrubs `gsk_...` keys and `Bearer ...` tokens to `[REDACTED_API_KEY]` / `Bearer [REDACTED]`. `file_service.py` masks quoted filesystem paths to `'<document>'`, and `save_uploaded_file()` returns a generic HTTP `500` message on disk write errors.

**Q24. How are security headers applied across both local and Docker deployments?**  
`record_process_time` in `backend/main.py` injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` on every API response. `frontend/nginx.conf` sets `server_tokens off;` plus `nosniff`, `SAMEORIGIN`, `X-XSS-Protection`, and `Referrer-Policy` on both SPA routes and static asset blocks.

---

## 9. Logging, Performance and Reliability

**Q25. How do request IDs help debugging?**  
`record_process_time` middleware reads or generates an 8-character hex `X-Request-ID` per request, stores it in `request_id_ctx` (`contextvars.ContextVar`), returns it in the `X-Request-ID` response header, and injects `[<req_id>]` into every log line via `RequestIdFilter` (`logging_config.py`). This lets developers correlate a client-side HTTP error or slow response directly to every extraction, FFmpeg, Whisper, and Groq log line for that request.

**Q26. How is filename log injection prevented?**  
`sanitize_filename()` in `logging_config.py` normalizes backslashes, strips directory paths via `os.path.basename`, and removes ASCII control characters (`\r`, `\n`, `\x00-\x1f`, `\x7f-\x9f`) before writing filenames to logs.

**Q27. What happens if temporary files fail to clean up during a crash?**  
All endpoints unlink uploaded files inside `finally:` blocks, `transcribe_media()` unlinks extracted `.wav` files in its own `finally:` block, and `cleanup_orphaned_uploads()` deletes any leftover files older than 1 hour on server startup.

---

## 10. Docker Deployment and Testing

**Q28. How is the Docker Compose stack organized?**  
`docker-compose.yml` runs `backend` (`backend/Dockerfile`: `python:3.11-slim` + `ffmpeg` + `curl` on port `8000`) and `frontend` (`frontend/Dockerfile`: `node:20-alpine` builder → `nginx:alpine` on port `3000`) over the `summarizer-net` bridge network, with health checks on both containers.

**Q29. Why does `docker-compose.yml` use named volumes and a read-only cert mount?**  
`backend_uploads:/app/uploads` isolates temporary upload storage, `whisper_cache:/root/.cache/huggingface` persists the ~787 MB `faster-whisper-small` model across container recreations, and `./docker/certs:/app/certs:ro` mounts optional custom CA certificates read-only for SSL-inspected networks.

**Q30. How is the application tested without spending Groq API tokens on every CI run?**  
The test strategy separates deterministic and live tests: `pytest` (9 test files covering core, advanced, reliability, security, regression, and Phases 1–4) and `python tests/test_suite.py --ci` mock LLM calls for fast offline validation in `.github/workflows/ci.yml`, while Playwright (`frontend/e2e/summarizer.spec.js`) mocks API routes by default and gates live Groq browser testing (`live-summarizer.spec.js`) behind `LIVE_E2E=true`.
