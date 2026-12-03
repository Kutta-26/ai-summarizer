# AI Summarizer — Evidence Capture Guide

This guide defines the organized evidence structure under `submission/evidence/` and provides exact manual capture instructions for assembling visual proof without exposing sensitive data or fabricating artifacts.

---

## Current Evidence Status

- **Directory Structure Created:** All 11 folders under `submission/evidence/` (`01-application-home/` through `11-test-results/`) are populated with verified screenshots and/or verbatim command output logs. See [`SUBMISSION_INDEX.md`](SUBMISSION_INDEX.md) Section 6 for the complete file inventory.
- **Verification Notes:** Existing directories under `test-results/` are internal Playwright failure-artifact folders and are not formatted submission screenshots.

---

## Evidence Folder Structure & Capture Checklist

| Folder | Target Page / Command | Required State to Capture | Captured Filename(s) |
| :--- | :--- | :--- | :--- |
| `submission/evidence/01-application-home/` | `http://localhost:3000` (Docker) or `http://localhost:5173` (Vite) | Initial load showing brand header, green **Backend Connected** pill, and all 8 navigation tabs | `application-home.png` |
| `submission/evidence/02-single-summary/` | **Single Document** tab | `document_a.txt` uploaded, **Generate Summary** completed, showing result card with word/char badges and **Copy** / **Download** buttons | `single-document-summary.png` |
| `submission/evidence/03-multiple-documents/` | **Multi-Document** tab | `document_a.txt` and `document_b.txt` listed under `Selected Documents (2)` with synthesized output card below | `multiple-document-summary.png` |
| `submission/evidence/04-key-points/` | **Key Points** tab | `keypoints_test.txt` uploaded, slider set to `5 points`, displaying `Extracted Key Points (5)` with individual copy buttons | `key-points-extraction.png` |
| `submission/evidence/05-comparison/` | **Compare Documents** tab | `compare_a.txt` (Doc A) and `compare_b.txt` (Doc B) compared, showing styled pill headings (`Similarities`, `Differences`, etc.) | `document-comparison.png` |
| `submission/evidence/06-update-summary/` | **Update Summary** tab | Baseline Q1 summary and updated Q2 text entered, showing `Update & Delta Analysis` with `New Information` / `Changed Information` / `Removed Information` pills | `06-update-delta-summary.png` |
| `submission/evidence/07-hierarchical/` | **Hierarchical** tab | Long document summarized showing master summary, **Contradiction Check** card, **Source Faithfulness Verification** card (with **Inspect Claims** expanded), and **Intermediate Section Summaries** (with **Inspect Sections** expanded showing `Importance: %`) | `07-hierarchical-overview.png`, `07-hierarchical-sections-faithfulness.png` |
| `submission/evidence/08-media/` | **Audio / Video** tab and **YouTube Video** tab | `voice_test.mp3`, sample `.mp4` video, and public YouTube URL processed showing result cards | `08-audio-summary.png`, `08-video-summary.png`, `08-youtube-summary.png` |
| `submission/evidence/09-api-docs/` | `http://127.0.0.1:8000/docs` | FastAPI Swagger UI showing endpoint groups (`System`, `Document Summarization`, `Analysis & Extraction`, `Media & Video`) and one executed `GET /health` response showing `X-Process-Time` & `X-Request-ID` headers | `09-swagger-ui.png`, `09-health-headers.png` |
| `submission/evidence/10-docker-health/` | Terminal (`docker compose ps`, `curl -i http://localhost:8000/health`, `curl -I http://localhost:3000/`, `docker compose logs`) | Both `ai-summarizer-backend` and `ai-summarizer-frontend` in `Up (healthy)` state, `HTTP/1.1 200 OK` responses, container logs, and security review | `docker-compose-ps.txt`, `backend-health-curl.txt`, `frontend-head-curl.txt`, `container-logs.txt`, `deployment-security-review.txt` |
| `submission/evidence/11-test-results/` | Terminal running test suites | Outputs of Linux container `pytest`, Linux container `tests/test_suite.py --ci`, `npm --prefix frontend run test:e2e`, `npm --prefix frontend run build`, and hierarchical rate-limit reviews | `full-pytest-linux-results.txt`, `full-pytest-linux-clean.txt`, `ci-regression-docker-linux.txt`, `playwright-e2e-results.txt`, `frontend-build-results.txt`, `hierarchical-rate-limit-review.txt`, `live-hierarchical-rebuilt-result.txt`, `pytest-results.txt`, `ci-regression-results.txt` |

---

## Privacy, Security & Redaction Rules

Before placing any screenshot or log snippet into `submission/evidence/`:

1. **Never capture `.env` files or API keys:** Do not open `.env` or `backend/.env` in an editor tab visible in screenshots, and ensure no `gsk_...` strings appear in terminal windows.
2. **Use repository sample inputs only:** Use `document_a.txt`, `document_b.txt`, `keypoints_test.txt`, `compare_a.txt`, `compare_b.txt`, and `voice_test.mp3` (or non-sensitive public sample documents). Do not upload personal, client, or confidential files.
3. **Check terminal prompts and browser bars:** Crop or blur browser bookmarks, personal emails, local user profile paths if sensitive, and any institutional proxy/VPN identifiers.
4. **Verify header/log cleanliness:** Confirm backend logs in Docker/terminal screenshots show `[REDACTED_API_KEY]` if any error fixture is shown, and never expose authorization headers.
