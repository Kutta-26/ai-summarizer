# AI Summarizer — Submission Index

## 1. Project Overview

- **Project Name:** AI Summarizer — Advanced AI Document & Media Intelligence Platform
- **Description:** Full-stack document, audio, video, and YouTube summarization platform built with a **React 18 + Vite 5** frontend and a **FastAPI (Python 3.11)** backend, combining **Groq Cloud** LLM inference (`openai/gpt-oss-20b`), **PyMuPDF / python-docx** document parsing, **FFmpeg + faster-whisper** local speech transcription, and deterministic/hybrid quality engines (importance, redundancy, faithfulness, contradiction checks).
- **GitHub Repository:** `https://github.com/Kutta-26/ai-summarizer`
- **Verified Branch:** `main`
- **Verified Starting HEAD Commit:** `2c61275` (`docs(release): finalize project validation and handover`)

---

## 2. Main Implemented Features

1. **Single-Document Summarization** (`.txt`, `.pdf`, `.docx`) with `short`/`medium`/`long`, `paragraph`/`bullets`/`table`, and `executive` controls (`POST /summarize`)
2. **Multi-Document Synthesis** across up to 10 files (`POST /summarize-multiple`)
3. **Key-Point Extraction** for 1–20 salient takeaways with per-point and bulk copy (`POST /key-points`)
4. **Comparative Summarization** of two documents with deterministic identical-text fast-path (`POST /compare`)
5. **Update / Delta Summarization** isolating new, changed, removed, and unchanged facts (`POST /update-summary`)
6. **Hierarchical Map-Reduce Summarization** with structure-aware chunking, parallel `ThreadPoolExecutor` mapping, importance scoring, redundancy filtering, faithfulness checking, and contradiction detection (`POST /summarize-hierarchical`)
7. **Audio & Video Summarization** using FFmpeg extraction + lazy-loaded offline `faster-whisper` INT8 transcription (`POST /summarize-media`)
8. **YouTube Transcript Summarization** via `youtube-transcript-api` (`POST /summarize-youtube`)
9. **Standalone Verification Endpoints** for faithfulness (`POST /check-faithfulness`) and contradiction detection (`POST /check-contradictions`) via REST API / Swagger UI
10. **Production Guardrails & Observability**: 10 MB streaming upload cap, 60k/100k/1M character bounds, `X-Request-ID` tracing, `X-Process-Time` latency header, HTTP security headers, and Docker Compose packaging

---

## 3. Documentation & Submission Package Index

| File | Purpose | Status |
| :--- | :--- | :--- |
| [`README.md`](README.md) | Project overview, setup, API reference, `curl` examples, and test commands | Updated with minor consistency fixes |
| [`PROJECT_HANDOVER.md`](PROJECT_HANDOVER.md) | Release handover, feature completeness matrix, env var reference, limitations | Updated with minor consistency fixes |
| [`TEST_REPORT.md`](TEST_REPORT.md) | Historical multi-day QA, pytest, CI regression, Playwright, security, and Docker verification log | Verified & preserved |
| [`DEMO_GUIDE.md`](DEMO_GUIDE.md) | Step-by-step demonstration script across all 9 workflows + guardrails/Swagger | Created |
| [`EVIDENCE_CAPTURE_GUIDE.md`](EVIDENCE_CAPTURE_GUIDE.md) | Manual screenshot capture checklist and redaction rules for `submission/evidence/` | Created |
| [`ARCHITECTURE_OVERVIEW.md`](ARCHITECTURE_OVERVIEW.md) | Code-verified architecture, document/media request traces, Docker, and security notes | Created |
| [`DEMO_SMOKE_TESTS.md`](DEMO_SMOKE_TESTS.md) | Live smoke tests executed on `2026-11-12` (exact results, timings, and blocked items) | Created |
| [`TECHNICAL_VIVA_QA.md`](TECHNICAL_VIVA_QA.md) | 30 technical viva Q&As across 10 core engineering topics | Created |
| [`SUBMISSION_INDEX.md`](SUBMISSION_INDEX.md) | Master submission entry point (this file) | Created |

---

## 4. Setup & Run Summary

- **Local Development:** See [`README.md`](README.md) (`Setup & Installation` and `Running the Application`). Copy `.env.example` to `.env` (or `backend/.env.example` to `backend/.env`) and set `GROQ_API_KEY`. Run Uvicorn on `127.0.0.1:8000` and Vite on `localhost:5173`.
- **Docker Compose:** See [`PROJECT_HANDOVER.md`](PROJECT_HANDOVER.md) (`Docker Deployment Instructions`). Run `docker compose up -d --build` to serve Frontend Nginx on `:3000` and FastAPI on `:8000`.

---

## 5. Test Evidence & Observed Results

### A. Day 16 Session 2 Live Verification & Regression Suite (`2026-11-25`)
- **Docker Compose Deployment:** **PASS** — Both `ai-summarizer-backend` (`0.0.0.0:8000->8000/tcp`) and `ai-summarizer-frontend` (`0.0.0.0:3000->80/tcp`) active and `Up (healthy)`. `GET /health` returned `HTTP/1.1 200 OK` (`{"status":"Running"}`) with `X-Process-Time`, `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`. Frontend `HEAD /` on `:3000` returned `HTTP/1.1 200 OK`.
- **Live UI Workflows Captured Today (Groq Cloud `openai/gpt-oss-20b` + `faster-whisper`):**
  - **Update / Delta Summary (`POST /update-summary`):** **PASS (LIVE)** — Verified delta breakdown (`New Information`, `Changed Information`, `Removed Information`, `Unchanged Information`, `Overall Update`).
  - **Hierarchical Map-Reduce (`POST /summarize-hierarchical`):** **PASS (LIVE)** — Verified 2-section Map-Reduce synthesis (`combined_enterprise_report.txt`), `Contradiction Check` (`CLEAN`), `Source Faithfulness Verification` (`MODERATE 69%`, expanded claims), and `Intermediate Section Summaries` (expanded with `Importance: 50%` / `39%`). *Note:* Both the initial run and the rebuilt-container run (`HIERARCHICAL_MAX_WORKERS=2` + cooldown pacing) with the 16-chunk `ARCHITECTURE_OVERVIEW.md` input hit Groq `RateLimitError` (the rebuilt run failed at section 12 with HTTP `500` in `39.79s`; see `live-hierarchical-rebuilt-result.txt`).
  - **Audio / Video & YouTube Summarization (`POST /summarize-media`, `POST /summarize-youtube`):** **PASS (LIVE)** — Processed `voice_test.mp3` (`195.6 KB`), `sample_video_test.mp4` (`225.9 KB`, FFmpeg audio extraction -> `faster-whisper` -> Groq), and public YouTube video `https://www.youtube.com/watch?v=aircAruvnKk` (transcript extraction -> Groq).
  - **Swagger API Docs (`GET /docs` & `GET /health`):** **PASS (LIVE)** — Verified OpenAPI 3.0.3 UI and interactive `GET /health` execution (`200 OK`).
- **Full Pytest Suite (Linux `ai-summarizer-backend` Container):**
  - **Current Codebase:** **149 PASSED, 0 failed, 2 warnings** (`5.90s`; verified in Linux container and Windows `.venv`; includes 12 hierarchical concurrency & rate-limit regression tests in `tests/test_advanced_features.py` and 2 exception-sanitization tests in `tests/test_security_hardening.py`).
  - **Day 16 Saved Log (`full-pytest-linux-results.txt`):** **139 PASSED, 0 failed, 2 warnings** (`3.51s`, earlier 4-test hierarchical checkpoint).
- **Native Windows `.venv` Pytest (`.\.venv\Scripts\python.exe -m pytest -v`):** Currently **149 PASSED, 1 warning** (`3.42s`); previously **BLOCKED** on Day 16 (`6 collection errors`, `50.92s`) when Windows Application Control blocked `.venv\Lib\site-packages\pymupdf\_mupdf.pyd` (see `pytest-results.txt`).
- **Native Windows `.venv` CI Suite (`.\.venv\Scripts\python.exe tests\test_suite.py --ci`):** **55/55 PASSING** in latest native run (`0` failed); an earlier Windows run hit **54/55 PASSING, 1 FAILED** when host `ffmpeg.exe` was blocked by Windows Application Control (`[WinError 4551]`), and Day 16 hit `_mupdf.pyd` import block (`ci-regression-results.txt`).
- **Linux Container CI Suite (`tests/test_suite.py --ci` in ephemeral `ai-summarizer-backend` container):** **55/55 PASSING, 0 failed** (deterministic CI mock mode with cached Whisper volume mounted read-only).
- **Playwright Browser E2E (`npm --prefix frontend run test:e2e`):** **10 PASSING**, 1 skipped (`live-summarizer.spec.js` gated by `LIVE_E2E`), 0 failed (`19.8s`).
- **Frontend Production Build (`npm --prefix frontend run build`):** **PASS** — 1,844 modules transformed, 0 errors, 0 warnings (`frontend/dist/` built in `3.00s`).

### B. Historical Test Suites & Manual QA Baseline (Day 15)
- **Pytest Unit Suite:** `135/135` passing (`53.00s`, prior to Windows Application Control block on `_mupdf.pyd`).
- **CI Regression Suite:** `55/55` passing across 7 core modules (`tests/test_suite.py --ci`, `24.03s`).
- **Playwright Browser E2E:** `10 passed, 1 skipped` (`LIVE_E2E` gated).
- **Manual QA Matrix (`FINAL_MANUAL_QA.md`):** `20/20` scenarios (`TC-QA-001` to `TC-QA-020`).

---

## 6. Evidence Capture Status

- **Folders Created:** All 11 target folders exist under `submission/evidence/` (`01-application-home/` through `11-test-results/`).
- **Evidence Status (Day 16 – Session 2 Complete, 11/11 Categories Populated):**
  - **Session 1 Screenshots (5/11):**
    - `submission/evidence/01-application-home/application-home.png`
    - `submission/evidence/02-single-summary/single-document-summary.png`
    - `submission/evidence/03-multiple-documents/multiple-document-summary.png`
    - `submission/evidence/04-key-points/key-points-extraction.png`
    - `submission/evidence/05-comparison/document-comparison.png`
  - **Session 2 Screenshots & Verification Artifacts (6/11):**
    - `submission/evidence/06-update-summary/06-update-delta-summary.png`
    - `submission/evidence/07-hierarchical/07-hierarchical-overview.png`
    - `submission/evidence/07-hierarchical/07-hierarchical-sections-faithfulness.png`
    - `submission/evidence/08-media/08-audio-summary.png`
    - `submission/evidence/08-media/08-video-summary.png`
    - `submission/evidence/08-media/08-youtube-summary.png`
    - `submission/evidence/09-api-docs/09-swagger-ui.png`
    - `submission/evidence/09-api-docs/09-health-headers.png`
    - `submission/evidence/10-docker-health/docker-compose-ps.txt`
    - `submission/evidence/10-docker-health/backend-health-curl.txt`
    - `submission/evidence/10-docker-health/frontend-head-curl.txt`
    - `submission/evidence/10-docker-health/container-logs.txt`
    - `submission/evidence/10-docker-health/deployment-security-review.txt`
    - `submission/evidence/11-test-results/full-pytest-linux-results.txt`
    - `submission/evidence/11-test-results/full-pytest-linux-clean.txt`
    - `submission/evidence/11-test-results/hierarchical-rate-limit-review.txt`
    - `submission/evidence/11-test-results/live-hierarchical-rebuilt-result.txt`
    - `submission/evidence/11-test-results/pytest-results.txt`
    - `submission/evidence/11-test-results/ci-regression-results.txt`
    - `submission/evidence/11-test-results/ci-regression-docker-linux.txt`
    - `submission/evidence/11-test-results/playwright-e2e-results.txt`
    - `submission/evidence/11-test-results/frontend-build-results.txt`

---

## 7. Known Limitations & Outstanding Items

1. **Windows Native CI Media / App Control Restriction:** On Windows hosts with Application Control policies, host `ffmpeg.exe` (`[WinError 4551]`) or `.venv` `_mupdf.pyd` can be blocked intermittently outside Docker. Verified in Linux Docker container: full `pytest` passes `149/149` and CI suite passes `55/55`.
2. **Groq Concurrent Rate Limits on Large Hierarchical Documents:** `hierarchical_summarize()` now caps Map workers at `2` (via `HIERARCHICAL_MAX_WORKERS`, clamped `1..4`), shares a per-run cooldown gate on `429 RateLimitError`, and cancels pending futures on failure; however, live Groq TPM/RPM limits still depend on account tier and document token volume.
3. **Skipped Live E2E:** Playwright `live-summarizer.spec.js` remains skipped without `LIVE_E2E=1` (`10/11` mocked E2E pass).
4. **Docker Security Limitations:** `docker-compose.yml` binds ports `8000:8000` and `3000:80` to `0.0.0.0` (all interfaces), and `backend/Dockerfile` runs as `root` (`uid=0`). Tighten to `127.0.0.1` bindings and a non-root `USER` before shared/production deployment.
5. **Application Limitations:** No OCR for scanned image-only PDFs, 10 MB upload cap, synchronous long-running HTTP requests, YouTube caption/network dependency, and no user authentication.
6. **Submission Completeness Note:** Confirm institution-specific internship submission formatting (e.g., PDF report template, video recording, or LMS portal upload rules) externally, as those portal requirements are not stored in this repository.
