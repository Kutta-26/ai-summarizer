# AI Summarizer — Focused API & Deployment Smoke Tests

**Execution Date:** 2026-11-12  
**Baseline Commit:** `2c61275` (`main`)  
**Environment:** Windows 11 host, Python 3.11 (`.venv`), Node.js / Vite dev server (`frontend`), Groq credentials configured in `.env` (values not printed).

---

## 1. Environment & Pre-Check Summary

| Check | Observation | Status |
| :--- | :--- | :---: |
| **Docker Desktop Daemon** | `docker compose ps` and `docker info` failed: `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.` | **BLOCKED** (daemon not running) |
| **Pre-existing Listeners** | Ports `3000`, `5173`, and `8000` had no active listeners before testing | Observed |
| **Groq Credentials** | `GROQ_API_KEY` present and non-placeholder in configuration (checked via boolean flag only) | Configured |
| **FFmpeg CLI on Host** | `C:\ProgramData\chocolatey\bin\ffmpeg.EXE` is on `PATH`, though direct invocation inside the sandbox hit Windows Application Control (`An Application Control policy has blocked this file`) | Restricted in sandbox |

---

## 2. Executed Smoke Test Results

Local native servers (`uvicorn main:app --host 127.0.0.1 --port 8000` and `npm run dev -- --port 5173`) were started, probed, and cleanly terminated after verification.

| Test Target | Method & Input | HTTP Status | Client Timing | Observed Response & Headers | Result |
| :--- | :--- | :---: | :---: | :--- | :---: |
| **Backend Root** | `GET http://127.0.0.1:8000/` | `200` | `13.0 ms` | Body: `{"message":"Welcome to AI Summarizer API"}`; `X-Process-Time: 0.0012s`; `X-Request-ID: 9c29a0b1`; `X-Content-Type-Options: nosniff`; `X-Frame-Options: DENY`; `Referrer-Policy: strict-origin-when-cross-origin`; `Content-Type: application/json` | **PASS** |
| **Backend Health** | `GET http://127.0.0.1:8000/health` | `200` | `2.1 ms` | Body: `{"status":"Running"}`; `X-Process-Time: 0.0007s`; `X-Request-ID: 19f667c7`; `X-Content-Type-Options: nosniff`; `X-Frame-Options: DENY`; `Referrer-Policy: strict-origin-when-cross-origin` | **PASS** |
| **Swagger OpenAPI Docs** | `GET http://127.0.0.1:8000/docs` | `200` | `12.8 ms` | Body length: `1016` bytes (`text/html; charset=utf-8`); `X-Process-Time: 0.0002s`; `X-Request-ID: 8a8fe016`; security headers present | **PASS** |
| **Frontend Homepage** | `GET http://127.0.0.1:5173/` | `200` | `435.1 ms` | Body length: `963` bytes (`Content-Type: text/html`) served by Vite dev server | **PASS** |
| **Document Summarization** | `POST http://127.0.0.1:8000/summarize` (`document_a.txt`, `length=short`, `format=paragraph`, `executive=false`) | `200` | `521.3 ms` | `X-Process-Time: 0.5160s`; `X-Request-ID: 5f5fa3ea`; returned valid JSON `summary` (293 chars) | **PASS** |
| **Audio Media Summarization** | `POST http://127.0.0.1:8000/summarize-media` (`voice_test.mp3`, `length=short`, `format=paragraph`, `executive=false`) | `200` | `14253.4 ms` (`14.25 s`) | `X-Process-Time: 14.2498s`; `X-Request-ID: 7fcd8f6f`; transcribed audio via `faster-whisper` and returned JSON `summary` (109 chars) | **PASS** |

---

## 3. Blocked or Not-Run Checks

| Check | Status | Reason |
| :--- | :---: | :--- |
| **Docker Compose Stack (`docker compose ps`, `:3000`, Docker `:8000`)** | **BLOCKED** | Docker Desktop Linux engine (`npipe:////./pipe/dockerDesktopLinuxEngine`) was not running during this session. |
| **Video Media Summarization (`POST /summarize-media` with `.mp4`)** | **NOT RUN** | No sample `.mp4`/video file exists in the repository, and host `ffmpeg.exe` is subject to Windows Application Control outside Docker. |
| **YouTube Summarization (`POST /summarize-youtube`)** | **NOT RUN** | Excluded from minimal smoke pass to avoid unnecessary external YouTube network/caption variability. |
| **Full Regression / Pytest / Playwright Suites** | **NOT RUN** (today) | Not re-executed in today's smoke pass; prior results remain documented in `TEST_REPORT.md` and `PROJECT_HANDOVER.md`. |

---

## 4. Day 15 Live Verification & Full 9-Workflow Suite

**Execution Date:** 2026-11-18  
**Baseline Commit:** `2c61275` (`main`)  
**Deployment Target:** Containerized Docker Compose stack (`ai-summarizer-backend` on port `8000`, `ai-summarizer-frontend` on port `3000`).  
**AI Model:** Groq Cloud `openai/gpt-oss-20b` (131,072 context window).  

### 4.1 Docker Stack Status
- `docker compose ps` confirmed both services `Up (healthy)`.
- Backend health (`http://localhost:8000/health`) and frontend UI (`http://localhost:3000/`) verified responding HTTP 200.
- Restart validation: `docker compose restart backend` successfully restarted and resumed `healthy` state in ~4s.

### 4.2 Full 9-Workflow Live API Execution Matrix

| # | Workflow / Endpoint | Test Input | HTTP Status | Timing | Request ID | Mode / Verification |
| :-: | :--- | :--- | :-: | :-: | :-: | :--- |
| 1 | `POST /summarize` | `document_a.txt` | `200` | `0.95 s` | `974ec218` | **PASS (LIVE Groq)** — Single-doc summary generated |
| 2 | `POST /summarize-multiple` | `document_a.txt` + `document_b.txt` | `200` | `1.16 s` | `31a18104` | **PASS (LIVE Groq)** — Multi-doc synthesis across 2 documents |
| 3 | `POST /key-points` | `keypoints_test.txt` (3 points) | `200` | `0.80 s` | `95d2d460` | **PASS (LIVE Groq)** — 3 salient key points extracted |
| 4 | `POST /compare` | `compare_a.txt` vs `compare_b.txt` | `200` | `1.30 s` | `ad653bd1` | **PASS (LIVE Groq)** — Full comparative analysis |
| 5 | `POST /update-summary` | Baseline Q1 vs Updated Q2 text | `200` | `1.79 s` | `45c3843a` | **PASS (LIVE Groq)** — New, changed, removed delta sections |
| 6 | `POST /summarize-hierarchical` | Sample text (chunk_size=1000) | `200` | `1.14 s` | `92ef1077` | **PASS (LIVE Groq)** — Map-reduce hierarchical synthesis |
| 7 | `POST /summarize-media` (Audio) | `voice_test.mp3` | `200` | `54.95 s` | `3e847814` | **PASS (LIVE Whisper + Groq)** — Speech transcribed & summarized |
| 8 | `POST /summarize-media` (Video) | Test `.mp4` video with speech | `200` | `18.39 s` | `2620358b` | **PASS (LIVE FFmpeg + Whisper + Groq)** — Video audio extracted & summarized |
| 9 | `POST /summarize-youtube` | Public YouTube URL (`dQw4w9WgXcQ`) | `200` | `2.84 s` | `45456532` | **PASS (LIVE Captions + Groq)** — YouTube transcript summarized |

*Note: All 9 workflows executed against the containerized backend under live Groq API connection with zero errors.*
