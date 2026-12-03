# AI Summarizer — Architecture & Technical Design Document

## 1. Problem Statement
Knowledge workers, analysts, and students process vast quantities of unstructured information across heterogeneous modalities: lengthy PDFs, multi-document briefings, technical podcasts, recorded webinars, and YouTube lectures. Traditional generic summaries often lack format flexibility, fail on large context boundaries, or cannot isolate delta changes across document revisions.

## 2. System Objectives
1. **Multi-Modal Ingestion**: Uniform handling of plain text, PDFs, Microsoft Word (`.docx`), audio files, video files, and YouTube streams.
2. **Context Adaptation**: Dynamic length and format controls (Short / Medium / Long; Paragraph / Bullets / Table) and Executive Summary syntheses.
3. **Complex Document Architectures**:
   - **Comparative Summarization**: Contrast two distinct viewpoints or versions.
   - **Hierarchical Map-Reduce**: Chunk and reduce long-form content beyond typical LLM context windows.
   - **Update / Delta Analysis**: Change-detection comparing previous summaries with incoming source material.
4. **Sub-Second to Low-Latency Inference**: Leveraging Groq's high-speed LPU infrastructure with localized transcription pipelines.

---

## 3. High-Level Architecture

```mermaid
flowchart TB
    subgraph Frontend [Presentation Layer - React + Vite]
        UI[App.jsx - 8 Specialized Tabs]
        APIService[api.js - Service Layer]
    end

    subgraph Backend [Application Layer - FastAPI]
        Router[API Router - /summarize.py]
        DocExtract[file_service.py\nPyMuPDF / python-docx]
        MediaPipe[media_service.py\nFFmpeg + faster-whisper]
        YTService[youtube_service.py\nyoutube-transcript-api]
        LLMService[groq_service.py\nPrompt Engineering & Orchestration]
    end

    subgraph External [External Services & Hardware]
        GroqAPI[Groq Cloud LLM API\nopenai/gpt-oss-20b]
        LocalCPU[Local CPU / Int8 Quantization]
        YTEndpoint[YouTube Caption Servers]
    end

    UI --> APIService
    APIService -->|REST / Multipart Form| Router

    Router --> DocExtract
    Router --> MediaPipe
    Router --> YTService

    MediaPipe --> LocalCPU
    YTService --> YTEndpoint

    DocExtract --> LLMService
    MediaPipe --> LLMService
    YTService --> LLMService

    LLMService --> GroqAPI
```

---

## 4. Subsystem Pipelines

### A. Document Parsing Pipeline
- **TXT**: Direct UTF-8 stream decoding.
- **PDF**: Fast in-memory parsing using PyMuPDF (`fitz`) extracting clean text blocks across all document pages.
- **DOCX**: XML traversal through `python-docx` extracting paragraph content.

### B. Audio / Video Transcription Pipeline
1. Uploaded media is validated against allowed file types (`.mp3`, `.wav`, `.m4a`, `.mp4`, `.mkv`, `.webm`, `.avi`, `.flac`, `.ogg`).
2. **Resilience & Lazy Initialization**: The `faster-whisper` model is lazy-loaded on first request, ensuring FastAPI server startup is instantaneous and never blocked by model initialization.
3. **OS Code Integrity & Smart App Control Compatibility**: On Windows environments enforcing Smart App Control (WDAC), unsigned third-party C-extensions (like PyAV `av.audio.codeccontext`) are blocked. The pipeline gracefully detects this and supplies an FFmpeg CLI audio decoding fallback, transforming media directly into 16 kHz mono float32 numpy arrays for `ctranslate2` Whisper.
4. Audio artifacts are unlinked in `finally` blocks to ensure disk hygiene.

### C. YouTube Transcript Extraction
1. Regex parses standard URLs, short links (`youtu.be`), embeds, and YouTube Shorts into an 11-character video ID.
2. `youtube-transcript-api` queries YouTube's automated caption track endpoints with translatable fallback.
3. Subtitle timing and musical bracket artifacts (e.g. `[Music]`) are sanitized into clean, coherent text.

### D. Hierarchical Map-Reduce Engine
1. **Map Step**: A structure-aware chunking algorithm partitions text along headings, chapter markers, and paragraphs into target-sized chunks (500–20,000 chars) with configurable overlap.
2. **Concurrent Chunk Processing**: Section chunks are dispatched concurrently using a bounded `ThreadPoolExecutor` configured via `HIERARCHICAL_MAX_WORKERS` (defaulting to `2`, clamped `1–4`) with a shared per-run rate-limit cooldown gate, reducing end-to-end latency while mitigating concurrent 429 bursts and preserving strict section sequence ordering.
3. **Reduce Step**: Section summaries (or intermediate batches for huge documents) are synthesized into a cohesive master overview matching the requested length and format.

---

## 5. Security, Reliability & Deployment Readiness
- **Secret Isolation**: Private Groq API keys are restricted to backend environment variables (`.env`), completely excluded from client-side code and frontend bundles.
- **Configurable CORS Strategy**: Supports explicit CORS origin white-listing via `CORS_ORIGINS` environment configuration while enforcing Starlette compliance for credentialed requests.
- **Storage Lifecycle & Hygiene**: Files are streamed into a standardized `backend/uploads/` directory with byte-level chunk limits (10 MB). Leftover or orphaned temporary files older than 1 hour are automatically pruned on server boot.
- **Frontend Safeguards**: Client-side instant validation flags unsupported extensions and oversized files before transfer begins. Form submit handlers employ `isLoading` guards to guarantee zero duplicate submissions.
- **Defensive Error Handling**: Non-technical HTTP 400/413/422 errors prevent internal stack trace leakage while providing clear remediation guidance.

---

## 6. Containerization & Deployment Strategy

```mermaid
flowchart TD
    subgraph DockerCompose [Docker Compose Environment]
        subgraph BackendContainer [Backend Container - Port 8000]
            PyApp[FastAPI App - Python 3.11-slim]
            FFmpegBin[FFmpeg CLI Native Binary]
            UploadVol[(Persistent Volume: /app/uploads)]
            HealthCheck[Healthcheck: curl /health]
        end

        subgraph FrontendContainer [Frontend Container - Port 3000]
            Nginx[Nginx Alpine Web Server]
            DistAssets[Optimized Vite Static Bundle]
            SPARouter[try_files $uri /index.html]
        end
    end

    User([Browser Client]) -->|HTTP :3000| Nginx
    Nginx --> DistAssets
    User -->|REST API :8000| PyApp
```

- **Backend Container (`backend/Dockerfile`)**: Built on `python:3.11-slim` with system FFmpeg and curl. Exposes port 8000 and runs Uvicorn. Implements a container-level healthcheck probing `/health`. Mounts persistent storage for `/app/uploads` without introducing unneeded databases or caches.
- **Frontend Container (`frontend/Dockerfile`)**: Multi-stage build (Node 20 Alpine builder -> Nginx Alpine runtime). Accepts `VITE_API_BASE_URL` build argument and serves compressed static assets with SPA fallback (`try_files $uri $uri/ /index.html;`) and security headers.
- **Docker Compose Orchestration (`docker-compose.yml`)**: Single command orchestration (`docker compose up --build`) coordinating backend and frontend over an isolated bridge network (`summarizer-net`).

---

## 7. CI/CD & Automated Quality Pipeline

- **Automated GitHub Actions (`.github/workflows/ci.yml`)**:
  - **Backend Quality Job**: Validates Python 3.11 on `ubuntu-latest`, installs FFmpeg, and executes the 55-test regression suite (`tests/test_suite.py --ci`).
  - **Deterministic CI Mode**: Tests run with mocked LLM provider (`--ci`), eliminating external rate limits, costs, and token exposure in CI runners.
  - **Frontend Quality Job**: Verifies clean production bundling with `npm ci` and `npm run build` under Node.js 20 (0 errors, 0 warnings).
  - **Security Audit Job**: Scans tracked files with `git ls-files` to enforce that zero `.env`, `.pem`, `.key`, or build artifacts enter version control.

---

## 8. Performance, Observability & Connection Pooling

- **Cross-Platform SSL Resilience & Connection Pooling**:
  - `get_groq_client()` leverages a custom `httpx.Client` equipped with `ssl.create_default_context()`.
  - Seamlessly resolves Windows System Root CA certificates as well as standard Linux/Docker CA bundles without external proxy failures.
  - Keeps 10-20 persistent keep-alive connections alive, eliminating repetitive TCP/TLS handshake latency on batch and parallel requests.
- **Request Latency Middleware & Observability**:
  - Every HTTP interaction records high-resolution wall-clock duration (`time.perf_counter()`).
  - Responses automatically attach `X-Process-Time` (e.g. `0.0016s`) and `X-Request-ID`, offering transparent client-side and APM visibility.
  - Structured logging across `ai_summarizer.http`, `ai_summarizer.media`, and `ai_summarizer.groq` traces execution milestones while guaranteeing zero credential or document content leakage.

---

## 9. Source-Grounded Faithfulness Checking (Phase 3)

The platform incorporates a layered, source-grounded faithfulness checking architecture (`backend/app/services/faithfulness_service.py`) designed to verify whether a generated summary is supported by the source document and detect unsupported or potentially hallucinated claims.

```mermaid
flowchart TD
    Source[Source Document] --> PreFilter[Sentence / Paragraph Chunking]
    Summary[Generated Summary] --> ClaimExtract[Claim Extraction: Factual, Quantitative, Dates, Entities]

    ClaimExtract --> DeterministicMatch[Candidate Evidence Retrieval: Token Overlap / Sequence Matcher]
    Source --> DeterministicMatch

    DeterministicMatch --> ValidationLayers{Deterministic Validation}
    ValidationLayers -->|Numerical Check| NumVal[Numerical / Percentage / Currency Validation]
    ValidationLayers -->|Date Check| DateVal[Date / Year Validation]
    ValidationLayers -->|Entity Check| EntityVal[Named Entity / Proper Noun Validation]

    NumVal & DateVal & EntityVal --> DecisionGate{Confident Classification?}
    DecisionGate -->|Yes: Supported / Unsupported| ScoreEngine[Faithfulness Scoring Engine]
    DecisionGate -->|No / Ambiguous| BoundedLLM[Optional Bounded LLM Verification with Groq]
    BoundedLLM -->|Graceful Fallback on Error| Fallback[Fallback to Deterministic Classification]
    Fallback --> ScoreEngine
    BoundedLLM --> ScoreEngine

    ScoreEngine --> Result[FaithfulnessResult: Score, Status, Claim Details]
```

### Verification Pipeline:
1. **Level 1 — Claim Extraction**: Decomposes summary into discrete factual claims, extracting quantities, percentages, currency, dates, and named entities without treating trivial boilerplate as claims.
2. **Level 2 — Source Evidence Matching**: Uses token Jaccard overlap, asymmetric containment, and sequence similarity to retrieve relevant candidate evidence passages from the source document.
3. **Level 3 — Numerical Validation**: Validates all numbers, percentages, and currencies. If numbers in the claim diverge from or are absent in source evidence (e.g. summary says 35% but source states 25%), the claim is classified as an **unsupported/inconsistent numerical claim** (not a contradiction, which belongs to a future phase).
4. **Level 4 — Date Validation**: Validates years, dates, and quarters against the source material.
5. **Level 5 — Entity Validation**: Lightweight proper-noun and technology name verification against the source document.
6. **Level 6 — Bounded LLM Verification**: Ambiguous or uncertain claims can be batched into a single Groq call with strict anti-hallucination prompts. Fails gracefully to deterministic classification on network error, rate limit, or timeout.
7. **Explainable Scoring**: Calculates bounded score $0.0 \le \text{score} \le 1.0$ mapped to categorical status (`HIGH` for $\ge 0.80$, `MODERATE` for $0.50$–$0.79$, `LOW` for $< 0.50$).
8. **Hierarchical & API Integration**: Integrated into the final synthesis phase of `POST /summarize-hierarchical` and accessible via standalone endpoint `POST /check-faithfulness`.

## Phase 4: Contradiction / Conflict Detection

To ensure output integrity, the system implements a dedicated contradiction and conflict detection engine.

### Deterministic-First Architecture
The system uses a strict deterministic-first approach rather than relying solely on LLMs. 
1. **Candidate Evidence Ranking**: Claims are ranked against source evidence units by semantic frame and topic overlap.
2. **Deterministic Rules**: Detected matches are run through five precise conflict categories:
   - **percentage_conflict**: Direct percentage mismatches.
   - **numerical_conflict**: Numerical conflicts where numbers refer to the same metric.
   - **temporal_conflict**: Date, month, year, or quarter conflicts.
   - **entity_conflict**: Entity substitution conflicts for exclusive transactions.
   - **factual_conflict**: Direct factual conflicts via antonym inversion or polarity negation.

### Bounded LLM Ambiguity Resolution
If a claim has high semantic overlap with a source candidate but does not trigger a deterministic rule, it is considered ambiguous.
- The system batches these ambiguous claims (up to a bounded limit of 5) and sends them to the LLM for verification.
- The LLM returns a structured JSON array validating whether it is a true contradiction.
- **Graceful Degradation**: If the LLM is unavailable, times out, or returns malformed data, the system gracefully degrades to the deterministic results without failing the request.

### API Endpoint & Response Schema
- **Endpoint**: `POST /check-contradictions`
- **Response**:
  ```json
  {
    "has_contradiction": true,
    "status": "CONFLICT_DETECTED",
    "total_conflicts": 1,
    "conflicts_by_type": {"percentage_conflict": 1},
    "claims_checked": 5,
    "conflicts": [
      {
        "claim": "...",
        "source_evidence": "...",
        "conflict_type": "percentage_conflict",
        "confidence": 0.95,
        "severity": "HIGH",
        "summary_value": "35%",
        "source_value": "25%",
        "reason": "..."
      }
    ]
  }
  ```

### Frontend Contradiction Display
The frontend integrates contradiction visualization into the Map-Reduce hierarchical summarization interface.
- It features a **Contradiction Status Indicator** displaying the number of contradictions detected or a "clean" status.
- An **Expandable Contradiction Card** shows the summary claim, source evidence, category, severity, confidence, and a clear reason for the conflict.

### Testing Coverage
The system includes robust unit tests covering:
- All 5 deterministic conflict categories.
- Bounded LLM ambiguity resolution.
- LLM timeout/error fallback and graceful degradation.
- Empty/invalid inputs and schema validation.
