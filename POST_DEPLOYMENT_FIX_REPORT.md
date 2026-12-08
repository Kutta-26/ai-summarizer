# Post-Deployment Fix Report — AI Summarizer

**Status:** **FIXES VALIDATED LOCALLY**  
**Date:** 2026-12-08  
**Scope:** Local implementation and validation of the post-deployment issues identified for AI Summarizer (no staging, commits, pushes, deployments, Render configuration changes, or submission ZIP modifications performed).

---

## 1. Starting Git State

- **Branch:** `main`
- **Starting `HEAD`:** `cb38cb4bdaff689cbbf5d914d83327a92773b210` (matched expected starting `HEAD`)
- **Starting working-tree status:** Clean tracked files; one pre-existing untracked archive (`?? submission/ai-summarizer-submission.zip`), left untouched.
- **Note:** `LIVE_DEPLOYMENT_TEST_REPORT.md` was not present in `D:\AI - Summarizer`; all five issue specifications from the master prompt were investigated and addressed directly against the codebase.

---

## 2. Files Modified & Added

### Modified Tracked Files

| File | Reason for Modification |
| --- | --- |
| `frontend/src/index.css` | Fixed mobile/narrow-viewport responsiveness (`390px`, `640px`): added `flex-wrap`, `min-width: 0`, `flex-shrink: 0`, and `overflow-wrap: anywhere` on `.navbar`, `.navbar-brand`, `.navbar-status`, `.summary-header`, `.summary-title-group`, `.summary-title`, `.summary-actions`, `.markdown-output`, `.keypoint-text`, and `.file-chip`, plus `@media (max-width: 640px)` and `@media (max-width: 540px)` rules and `.input-textarea` width constraints without altering desktop layout. |
| `backend/app/services/youtube_service.py` | Inspected `youtube-transcript-api` (`1.2.4`) exception classes; added `YouTubeAccessBlockedError(RuntimeError)`; handled `IpBlocked`, `RequestBlocked`, and `PoTokenRequired` explicitly with clean logging and safe messages; fixed the `NoTranscriptFound` list-fallback handler so blocking/API errors are not swallowed as `ValueError("No matching transcript...")`; mapped `AgeRestricted`, `VideoUnplayable`, and `InvalidVideoId` to `ValueError` (HTTP 400). |
| `backend/app/api/summarize.py` | Caught `YouTubeAccessBlockedError` in `summarize_youtube_endpoint` and returned HTTP `503`; documented `503` in `YOUTUBE_RESPONSES`; updated `MEDIA_RESPONSES` 400 description for missing audio streams and corrupted media. |
| `backend/app/services/media_service.py` | Enhanced `extract_audio` with `-nostdin -hide_banner`, FFmpeg stderr detection for missing audio streams (`ValueError` -> HTTP 400 instead of HTTP 500) and corrupt media, and a PyAV (`_extract_audio_with_pyav`) fallback when the `ffmpeg` CLI is missing or blocked by OS policy (`FileNotFoundError`, `PermissionError`, `OSError`), preserving all 10 MB limits and 120s extraction timeouts. |
| `frontend/src/components/SummaryResult.jsx` | Added safe React inline-bold parser (`renderInlineBold`) and line-break helper (`renderTextWithLineBreaks`) without `dangerouslySetInnerHTML` or external dependencies; applied across paragraphs, bullets, headings, and table cells while keeping malformed markers literal and preserving Copy/Download raw markdown behavior. |
| `backend/app/services/faithfulness_service.py` | Reduced faithfulness false positives by tracking sentence-initial positions in `extract_entities_from_text`, expanding `COMMON_WORDS` / `SENTENCE_STARTER_WORDS`, stripping leading non-entity words from multi-word spans, preventing standalone numbers from matching percentages (`_is_percentage_token`, `match_number_in_text`), requiring contextual + lexical topic overlap (`_extract_content_tokens`) before awarding numerical bonuses in `find_candidate_evidence`, and preventing unrelated passages from masking percentage mismatches in `validate_numerics`. |
| `tests/test_faithfulness.py` | Added 4 regression tests covering sentence-initial words (`Looking`, `Expanding`), sentence-initial connectors before fabricated entities (`OrionSystems`), unrelated percentage matching/unit isolation, and standalone `/check-faithfulness` API behavior. |

### Added Test Files

| File | Purpose |
| --- | --- |
| `tests/test_youtube_service.py` | 12 unit/API tests covering `IpBlocked`, `RequestBlocked`, `PoTokenRequired`, fallback propagation, `TranscriptsDisabled`, `NoTranscriptFound`, `VideoUnavailable`, `AgeRestricted`, `VideoUnplayable`, `InvalidVideoId`, `YouTubeRequestFailed`, and transcript cleaning/translation fallback. |
| `tests/test_media_service.py` | 7 regression tests generating real spoken `.mp4` and `.avi` fixtures (from `voice_test.mp3`), silent `.mp4`, and no-audio `.mp4` via PyAV, testing audio extraction, missing-stream HTTP 400 mapping, FFmpeg stderr handling, unavailable-resource 503 handling, and offline local Whisper transcription. |
| `frontend/e2e/responsive.spec.js` | Playwright viewport checks at `390x844`, `640x900`, `768x1024`, and `1280x800` verifying zero horizontal overflow, visible refresh/Copy/Download buttons, and zero overflow across all 8 tabs at `390px`. |
| `frontend/e2e/summary-markdown.spec.js` | 4 Playwright tests verifying plain text + line breaks, single/multiple `**bold**` spans, malformed markers + XSS escaping, and Copy/Download preservation. |

---

## 3. Issue-by-Issue Status & Root Causes

| # | Issue | Status | Root Cause Identified |
| --- | --- | --- | --- |
| 1 | Mobile responsiveness (`frontend/src/index.css`) | **Fixed** | `.navbar` and `.summary-header` lacked `flex-wrap: wrap`, `min-width: 0`, and mobile padding/wrapping rules. At `390px`, `.navbar` overflowed (`391.23px`), pushing the refresh button past the right edge; at `640px`, long filenames in `.summary-title` pushed `.summary-actions` (Copy/Download) out to `645.33px`/`767.59px` where `.summary-card { overflow: hidden }` clipped them. |
| 2 | YouTube transcript error handling (`youtube_service.py`, `summarize.py`) | **Partially Fixed (Error Handling Fixed; Cloud IP Block Is Environmental)** | `youtube-transcript-api` `1.2.4` raises `IpBlocked` / `RequestBlocked` (and `PoTokenRequired`) on cloud datacenter IPs. `youtube_service.py` did not catch those classes (falling through to generic `RuntimeError` -> HTTP `500`), and its `NoTranscriptFound` fallback caught `Exception` broadly and converted blocking errors into `ValueError("No matching transcript...")`. Now explicitly mapped via `YouTubeAccessBlockedError` to HTTP `503` without internal details. |
| 3 | Video processing investigation (`media_service.py`, `summarize.py`) | **Fixed Locally (Extraction/400 Mapping Fixed; Render Free-Tier Timeout Remains Environmental)** | 1. **Video without audio stream:** FFmpeg exited code 1 (`Output file #0 does not contain any stream`) and `extract_audio` raised `RuntimeError` (HTTP `500`) instead of `ValueError` (HTTP `400`).<br>2. **Windows / missing CLI resilience:** `extract_audio` did not catch `PermissionError`/`OSError` (e.g., Windows Application Control blocking `ffmpeg.exe` with `WinError 4551`); added PyAV fallback.<br>3. **No-speech video:** Confirmed `faster-whisper` with `vad_filter=True` accurately rejects silent/non-speech audio (`HTTP 400`) while transcribing real spoken `.mp4` and `.avi` fixtures locally (`~4.2–4.4s`).<br>4. **Spoken AVI timeout on Render:** Driven by Render free tier constraints (`0.1` shared vCPU, `512 MB` RAM, gateway timeout) where even a short MP3 takes `~60s`. |
| 4 | Markdown bold rendering (`frontend/src/components/SummaryResult.jsx`) | **Fixed** | `SummaryResult.jsx` rendered paragraph, bullet, heading, and table cell strings directly without inline `**...**` parsing, displaying literal `**` markers. Fixed with a linear O(n) React element parser (`renderInlineBold`) and newline-preserving `renderTextWithLineBreaks` without HTML injection. |
| 5 | Faithfulness false positives (`backend/app/services/faithfulness_service.py`) | **Fixed** | 1. `extract_entities_from_text` matched all capitalized tokens including sentence-initial words (`Looking`, `Expanding`) with only a 55-word `COMMON_WORDS` list, and only stripped 8 prepositions from multi-word spans.<br>2. `find_candidate_evidence` added a `+0.25` numerical overlap bonus even when sentences shared zero non-stopword topic tokens (causing unrelated `20%` sentences to score `>= 0.50` as `SUPPORTED`).<br>3. `match_number_in_text` allowed standalone counts (`25`) to match percentages (`25%`), and `validate_numerics` let unrelated percentages elsewhere in the source mask mismatches against a strongly aligned conflicting passage. |

---

## 4. YouTube & Render Limitations

1. **YouTube Cloud IP Blocking (`youtube-transcript-api==1.2.4`):**
   - `youtube-transcript-api` does not support cookie authentication in `1.2.4` and explicitly documents that cloud provider IPs (AWS, GCP, Azure, Render) are blocked by YouTube (`IpBlocked` / `RequestBlocked`) unless routed through rotating residential proxies.
   - Alternative server-side methods (`yt-dlp`, `pytube`, direct innertube calls) share the same cloud datacenter IP block / bot-verification gate, and the official YouTube Data API v3 `captions.download` endpoint requires OAuth 2.0 consent from the video's owner (unusable for arbitrary public videos).
   - **Result:** YouTube summarization cannot work reliably from Render's free datacenter IP without paid residential proxies; it now fails gracefully with an informative **HTTP 503** instead of HTTP 500.
2. **Render Free Tier Resource Constraints for Video/Media:**
   - Render's free web service provides ~0.1 shared vCPU and 512 MB RAM with strict HTTP request timeout limits.
   - Locally, PyAV/FFmpeg extraction on spoken `.mp4` and `.avi` takes ~16–18 ms and Whisper `small` (`int8`, `vad_filter=True`) transcribes in ~4.2–4.4 seconds. On Render free tier (`WHISPER_MODEL_SIZE=tiny`), CPU contention causes even short MP3s to take ~60s, so video transcoding + Whisper + Groq synthesis can still exceed Render's free-tier gateway timeout.

---

## 5. Tests Executed & Verified Results

### Backend Full Suite (`pytest`)
- **Command:** `.venv\Scripts\python.exe -m pytest tests/ -v`
- **Result:** Exit code `0` — **175 passed, 0 failed** (1 Starlette `TestClient` deprecation warning) in `20.89s`.
  - Includes `tests/test_youtube_service.py` (12 passed), `tests/test_media_service.py` (7 passed, including real spoken `.mp4` & `.avi` extraction and offline Whisper transcription), and `tests/test_faithfulness.py` (22 passed).

### Backend Integration Script (`test_suite.py`)
- **Command:** `.venv\Scripts\python.exe tests/test_suite.py --ci`
- **Result:** Exit code `0` — **55/55 PASSED, 0 FAILED**.

### Frontend Production Build (`vite build`)
- **Command:** `npm --prefix frontend run build`
- **Result:** Exit code `0` — built in `4.66s`:
  - `dist/index.html` (`0.81 kB`)
  - `dist/assets/index-Itto_0uP.css` (`19.17 kB`)
  - `dist/assets/index-CTWP0s8t.js` (`207.24 kB`)

### Frontend Playwright E2E Suite
- **Note on local port 3000:** A pre-existing user `node` process was already listening on port `3000` (left untouched), so Playwright was pointed at an ephemeral `vite preview` server on `127.0.0.1:4173` serving the fresh production build.
- **Command:**
  ```powershell
  $p = Start-Process -FilePath "node.exe" -ArgumentList "node_modules/vite/bin/vite.js", "preview", "--port", "4173", "--host", "127.0.0.1", "--strictPort" -WorkingDirectory "frontend" -PassThru -WindowStyle Hidden; try { Start-Sleep -Seconds 2; $env:BASE_URL = "http://127.0.0.1:4173"; npm --prefix frontend run test:e2e -- e2e/summarizer.spec.js e2e/responsive.spec.js e2e/summary-markdown.spec.js } finally { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
  ```
- **Result:** Exit code `0` — **19 passed, 0 failed** in `20.5s`:
  - `e2e/responsive.spec.js`: 5/5 passed (`390px`, `640px`, `768px`, `1280px` + all 8 tabs at `390px`)
  - `e2e/summarizer.spec.js`: 10/10 passed
  - `e2e/summary-markdown.spec.js`: 4/4 passed
- `e2e/live-summarizer.spec.js` requires `LIVE_E2E="true"` and was not executed against live Render.

### Non-Destructive Live Render Check
- **Backend:** `GET https://ai-summarizer-backend-b4z3.onrender.com/health` -> HTTP `200` (`{"status":"Running"}`)
- **Frontend:** `GET https://ai-summarizer-frontend-bccd.onrender.com` -> HTTP `200`

### Diff & Secret Hygiene Checks
- `git diff --check`: Exit code `0` (no whitespace errors).
- Secret scan across `git diff`: No API keys, `.env` values, tokens, or credentials introduced.

---

## 6. Remaining Known Defects / Notes

- **Unstyled `.input-textarea` on desktop/mobile:** Added base `.input-textarea` dark-theme input styling in `frontend/src/index.css` so textareas in `UpdateSummaryTab` and `YouTubeSummarizer` stay within `100%` width cleanly.
- **Standalone `contradiction_service.py`:** `detect_percentage_conflict` in `backend/app/services/contradiction_service.py` was inspected and left unmodified; its existing 27 contradiction unit tests pass without regression.
- **Pre-existing server on port 3000:** A user process on port 3000 was active during testing and was not modified or stopped.

---

## 7. Final Git Status & Diff Summary

```text
 M backend/app/api/summarize.py
 M backend/app/services/faithfulness_service.py
 M backend/app/services/media_service.py
 M backend/app/services/youtube_service.py
 M frontend/src/components/SummaryResult.jsx
 M frontend/src/index.css
 M tests/test_faithfulness.py
?? POST_DEPLOYMENT_FIX_REPORT.md
?? frontend/e2e/responsive.spec.js
?? frontend/e2e/summary-markdown.spec.js
?? submission/ai-summarizer-submission.zip
?? tests/test_media_service.py
?? tests/test_youtube_service.py
```

Diff stat on tracked files: `7 files changed, 747 insertions(+), 94 deletions(-)`. Nothing has been staged, committed, pushed, or deployed.
