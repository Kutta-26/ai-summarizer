import os
import io
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# Ensure backend directory is in path
backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from main import app
from app.services.youtube_service import extract_video_id, fetch_youtube_transcript
from app.services.media_service import validate_media_file
from app.services.groq_service import chunk_text

client = TestClient(app)


# ============================================================
# 1. MULTI-DOCUMENT SUMMARIZATION
# ============================================================

def test_multi_document_summarization():
    """Verify multi-document cross-synthesis endpoint."""
    captured_messages = []

    def mock_chat(messages, temperature=0.2, operation="operation", response_format=None):
        captured_messages.append(messages[1]["content"])
        return "Consolidated summary across doc1 and doc2."

    with patch("app.services.groq_service._call_groq_chat", side_effect=mock_chat):
        res = client.post(
            "/summarize-multiple",
            files=[
                ("files", ("doc1.txt", b"First document discusses cloud architecture.", "text/plain")),
                ("files", ("doc2.txt", b"Second document covers database optimization.", "text/plain"))
            ],
            data={"length": "medium", "format": "bullets", "executive": "false"}
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "Consolidated summary" in data["summary"]

    # Verify document delimiters in prompt
    prompt = captured_messages[0]
    assert "--- Document: doc1.txt ---" in prompt
    assert "--- Document: doc2.txt ---" in prompt


def test_multi_document_empty_files_rejected():
    """Verify empty file array returns 422 or 400."""
    res = client.post(
        "/summarize-multiple",
        data={"length": "medium", "format": "paragraph"}
    )
    assert res.status_code == 422


# ============================================================
# 2. DOCUMENT COMPARISON
# ============================================================

def test_document_comparison():
    """Verify side-by-side comparison of two documents."""
    captured_messages = []

    def mock_chat(messages, temperature=0.2, operation="operation", response_format=None):
        captured_messages.append(messages[1]["content"])
        return (
            "Document A Summary: Feature X\n\n"
            "Document B Summary: Feature Y\n\n"
            "Similarities: Both are web frameworks\n\n"
            "Differences: Performance and syntax differ"
        )

    with patch("app.services.groq_service._call_groq_chat", side_effect=mock_chat):
        res = client.post(
            "/compare",
            files={
                "file_a": ("framework_a.txt", b"Framework A uses synchronous threads.", "text/plain"),
                "file_b": ("framework_b.txt", b"Framework B uses an async event loop.", "text/plain")
            }
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "Similarities" in data["summary"]

    prompt = captured_messages[0]
    assert "DOCUMENT A" in prompt
    assert "DOCUMENT B" in prompt
    assert "factual contradictions" in prompt or "Differences" in prompt


def test_document_comparison_identical_documents():
    """Verify comparing identical documents returns deterministic output without LLM calls."""
    with patch("app.services.groq_service._call_groq_chat") as mock_chat:
        res = client.post(
            "/compare",
            files={
                "file_a": ("doc.txt", b"Exact same operational text across both.", "text/plain"),
                "file_b": ("doc.txt", b"Exact same operational text across both.", "text/plain")
            }
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "identical" in data["summary"].lower()
        assert "Differences:\nNone identified." in data["summary"]
        assert not mock_chat.called, "Should not invoke LLM when documents are completely identical"


def test_document_comparison_context_limit_guard():
    """Verify comparing documents exceeding 60,000 characters returns 400."""
    res = client.post(
        "/compare",
        files={
            "file_a": ("huge.txt", ("A" * 65000).encode("utf-8"), "text/plain"),
            "file_b": ("normal.txt", b"Normal length document", "text/plain")
        }
    )
    assert res.status_code == 400
    assert "60,000 characters" in res.json()["detail"]


def test_document_comparison_empty_and_whitespace():
    """Verify comparing empty or whitespace-only files returns 400."""
    # 0-byte file
    res1 = client.post(
        "/compare",
        files={
            "file_a": ("empty.txt", b"", "text/plain"),
            "file_b": ("valid.txt", b"Valid content", "text/plain")
        }
    )
    assert res1.status_code == 400

    # Whitespace only file
    res2 = client.post(
        "/compare",
        files={
            "file_a": ("spaces.txt", b"   \n\t  ", "text/plain"),
            "file_b": ("valid.txt", b"Valid content", "text/plain")
        }
    )
    assert res2.status_code == 400
    assert "No readable text" in res2.json()["detail"]


# ============================================================
# 3. UPDATE / DELTA SUMMARY
# ============================================================

def test_update_summary_delta_detection():
    """Verify update summary endpoint detects additions, changes, and removals."""
    captured_messages = []

    def mock_chat(messages, temperature=0.2, operation="operation", response_format=None):
        captured_messages.append(messages[1]["content"])
        return (
            "New Information:\n- Added GraphQL support.\n\n"
            "Changed Information:\n- Deprecated Python 3.8 support.\n\n"
            "Removed Information:\nNone identified.\n\n"
            "Unchanged Information:\n- Core REST architecture remains active."
        )

    with patch("app.services.groq_service._call_groq_chat", side_effect=mock_chat):
        res = client.post(
            "/update-summary",
            data={
                "previous_summary": "Version 1.0 supports REST API and Python 3.8.",
                "current_text": "Version 2.0 supports REST API, GraphQL, and Python 3.11+. Python 3.8 is deprecated."
            }
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "New Information" in data["summary"]

    prompt = captured_messages[0]
    assert "PREVIOUS SUMMARY" in prompt
    assert "CURRENT DOCUMENT" in prompt
    assert "Changed Information" in prompt


def test_update_summary_identical_content():
    """Verify identical previous summary and current document returns deterministic output without LLM."""
    with patch("app.services.groq_service._call_groq_chat") as mock_chat:
        res = client.post(
            "/update-summary",
            data={
                "previous_summary": "Q3 profit was $5 million with 12% margin.",
                "current_text": "Q3 profit was $5 million with 12% margin."
            }
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "New Information:\nNone identified." in data["summary"]
        assert "Changed Information:\nNone identified." in data["summary"]
        assert "Removed Information:\nNone identified." in data["summary"]
        assert "identical" in data["summary"].lower()
        assert not mock_chat.called, "Should not invoke LLM when summary and content are identical"


def test_update_summary_context_limit_guard():
    """Verify update-summary returns 400 when input text exceeds 60,000 characters."""
    res = client.post(
        "/update-summary",
        data={
            "previous_summary": "Baseline summary",
            "current_text": "X" * 65000
        }
    )
    assert res.status_code == 400
    assert "60,000 characters" in res.json()["detail"]


def test_update_summary_validation_rejections():
    """Verify update-summary rejects empty, whitespace, and missing fields."""
    # Whitespace previous
    r1 = client.post("/update-summary", data={"previous_summary": "   ", "current_text": "Valid"})
    assert r1.status_code == 400
    assert "Previous summary cannot be empty" in r1.json()["detail"]

    # Whitespace current
    r2 = client.post("/update-summary", data={"previous_summary": "Valid", "current_text": "   "})
    assert r2.status_code == 400
    assert "Current document cannot be empty" in r2.json()["detail"]

    # Missing field
    r3 = client.post("/update-summary", data={"current_text": "Valid"})
    assert r3.status_code == 422


# ============================================================
# 4. HIERARCHICAL SUMMARIZATION & CHUNKING
# ============================================================

def test_chunking_heading_awareness():
    """Verify chunk_text splits cleanly along headings and paragraphs."""
    sample_text = (
        "# Introduction\n\n"
        "This is the introductory section explaining the project scope.\n\n"
        "# Methodology\n\n"
        "Here are the research methods and data collection procedures.\n\n"
        "# Results\n\n"
        "Here are the final numerical results and benchmarks."
    )
    chunks = chunk_text(sample_text, chunk_size=100)
    assert len(chunks) >= 3
    # Check that chunks preserve section content
    assert any("Introduction" in c for c in chunks)
    assert any("Methodology" in c for c in chunks)
    assert any("Results" in c for c in chunks)


def test_hierarchical_endpoint_enrichment():
    """Verify hierarchical summarization includes importance, redundancy, faithfulness, and contradictions."""
    long_doc = (
        "# Chapter 1: Introduction\n"
        "Revenue grew by 25% to $4.2 million in Q4 2025. " * 15 + "\n\n"
        "# Chapter 2: Technical Architecture\n"
        "The distributed cluster deployed 12 nodes across 3 availability zones. " * 15 + "\n\n"
        "# Chapter 3: Duplicate Summary\n"
        "Revenue grew by 25% to $4.2 million in Q4 2025. " * 15
    )

    with patch(
        "app.services.groq_service._call_groq_chat",
        return_value="Unified final master summary of the document."
    ):
        res = client.post(
            "/summarize-hierarchical",
            files={"file": ("long_doc.txt", long_doc.encode("utf-8"), "text/plain")},
            data={"chunk_size": 1500, "length": "medium", "format": "paragraph"}
        )
        assert res.status_code == 200
        data = res.json()

        # Check required fields
        assert "final_summary" in data
        assert "section_summaries" in data
        assert "total_sections" in data
        assert "redundant_sections_count" in data
        assert "faithfulness" in data
        assert "contradictions" in data

        # Check section summary attributes
        for sec in data["section_summaries"]:
            assert "section_index" in sec
            assert "summary" in sec
            assert "importance_score" in sec
            assert "is_redundant" in sec

        # Check faithfulness schema
        assert "faithfulness_score" in data["faithfulness"]
        assert "status" in data["faithfulness"]

        # Check contradiction schema
        assert "has_contradiction" in data["contradictions"]
        assert "status" in data["contradictions"]


# ============================================================
# 5. MEDIA WORKFLOW (VALIDATION & MOCKED TRANSCRIBE)
# ============================================================

def test_media_file_validation():
    """Verify validate_media_file accepts allowed audio/video and rejects invalid."""
    valid_exts = ["song.mp3", "audio.wav", "track.m4a", "video.mp4", "movie.mkv", "clip.mov", "stream.webm", "file.avi", "lossless.flac", "audio.ogg"]
    for fname in valid_exts:
        assert validate_media_file(fname) is not None

    invalid_exts = ["doc.pdf", "text.txt", "doc.docx", "script.py", "app.exe"]
    for fname in invalid_exts:
        try:
            validate_media_file(fname)
            assert False, f"Should have failed for {fname}"
        except ValueError:
            pass


def test_summarize_media_endpoint_mocked():
    """Verify /summarize-media executes audio pipeline and Groq synthesis."""
    with patch("app.api.summarize.transcribe_media", return_value="The conference keynote discussed AI engineering advancements."), \
         patch("app.api.summarize.summarize_text", return_value="Keynote summary: AI engineering advancements were discussed."):
        res = client.post(
            "/summarize-media",
            files={"file": ("speech.wav", b"RIFF dummy wav binary data", "audio/wav")},
            data={"length": "short", "format": "paragraph"}
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "Keynote summary" in data["summary"]


def test_summarize_media_no_speech_detected_returns_400():
    """Verify /summarize-media returns HTTP 400 when Whisper detects no speech."""
    with patch("app.api.summarize.transcribe_media", side_effect=ValueError("Whisper did not detect any speech in the media file.")):
        res = client.post(
            "/summarize-media",
            files={"file": ("silent.wav", b"dummy silent wav", "audio/wav")},
            data={"length": "short", "format": "paragraph"}
        )
        assert res.status_code == 400
        assert "Whisper did not detect any speech" in res.json()["detail"]


# ============================================================
# 6. YOUTUBE WORKFLOW (VIDEO ID EXTRACTION & MOCKED RETRIEVAL)
# ============================================================

def test_youtube_video_id_extraction():
    """Verify extract_video_id extracts 11-char ID from all supported URL patterns."""
    test_urls = [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/v/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/watch?feature=shared&v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("dQw4w9WgXcQ", "dQw4w9WgXcQ"),
    ]
    for url, expected_id in test_urls:
        assert extract_video_id(url) == expected_id, f"Failed extracting video ID from {url}"


def test_youtube_summarization_mocked():
    """Verify /summarize-youtube extracts transcript and synthesizes summary."""
    with patch(
        "app.api.summarize.fetch_youtube_transcript",
        return_value="Welcome to this tutorial on building scalable web APIs with FastAPI."
    ), patch(
        "app.api.summarize.summarize_text",
        return_value="This video covers building scalable web APIs using FastAPI."
    ):
        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "length": "short", "format": "paragraph"}
        )
        assert res.status_code == 200
        data = res.json()
        assert "summary" in data
        assert "FastAPI" in data["summary"]


# ============================================================
# 7. INPUT VALIDATION & RESOURCE SAFETY HARDENING (SECURITY)
# ============================================================

def test_summarize_multiple_max_files_guard():
    """Verify uploading more than 10 documents triggers HTTP 400."""
    files = [
        ("files", (f"doc_{i}.txt", b"Document content sample.", "text/plain"))
        for i in range(11)
    ]
    res = client.post("/summarize-multiple", files=files)
    assert res.status_code == 400
    assert "maximum of 10 documents" in res.json().get("detail", "").lower()


def test_summarize_multiple_combined_context_guard():
    """Verify combined multi-document text > 60,000 chars triggers HTTP 400."""
    large_doc1 = ("Large document content part A. " * 1500).encode("utf-8")  # ~46k chars
    large_doc2 = ("Large document content part B. " * 1500).encode("utf-8")  # ~46k chars
    files = [
        ("files", ("doc1.txt", large_doc1, "text/plain")),
        ("files", ("doc2.txt", large_doc2, "text/plain")),
    ]
    res = client.post("/summarize-multiple", files=files)
    assert res.status_code == 400
    assert "combined document text exceeds 60,000 characters" in res.json().get("detail", "").lower()


def test_hierarchical_max_sections_guard():
    """Verify documents generating > 100 chunks trigger HTTP 400 protection against thread pool overload."""
    # With chunk_size=500, 52,000 chars will generate >100 chunks
    large_text = ("Section content line. " * 2500).encode("utf-8")  # ~55k chars
    res = client.post(
        "/summarize-hierarchical",
        files={"file": ("large_sections.txt", large_text, "text/plain")},
        data={"chunk_size": 500}
    )
    assert res.status_code == 400
    assert "too many sections" in res.json().get("detail", "").lower()


def test_faithfulness_oversized_summary_guard():
    """Verify summary text > 60,000 chars triggers HTTP 400."""
    huge_summary = "Factual claim summary sentence. " * 2500
    res = client.post(
        "/check-faithfulness",
        data={"source_text": "Source text content.", "summary_text": huge_summary}
    )
    assert res.status_code == 400
    assert "exceeds maximum context limit" in res.json().get("detail", "").lower()


def test_contradiction_oversized_summary_guard():
    """Verify summary text > 60,000 chars triggers HTTP 400."""
    huge_summary = "Contradiction claim sentence. " * 2500
    res = client.post(
        "/check-contradictions",
        data={"source_text": "Source text content.", "summary_text": huge_summary}
    )
    assert res.status_code == 400
    assert "exceeds maximum context limit" in res.json().get("detail", "").lower()


# ============================================================
# 7. HIERARCHICAL CONCURRENCY & RATE-LIMIT HARDENING TESTS
# ============================================================

def test_hierarchical_small_single_chunk_fast_path():
    """Verify small single-chunk document completes hierarchical endpoint cleanly."""
    small_doc = "AI Summarizer processes short documents in a single section."
    with patch(
        "app.services.groq_service._call_groq_chat",
        return_value="Single section summary."
    ):
        res = client.post(
            "/summarize-hierarchical",
            files={"file": ("small.txt", small_doc.encode("utf-8"), "text/plain")},
            data={"chunk_size": 2000, "length": "short", "format": "paragraph"}
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total_sections"] == 1
        assert data["final_summary"] == "Single section summary."


def test_hierarchical_large_multichunk_bounded_concurrency():
    """Verify large multi-chunk document caps concurrent Map workers at 2 by default."""
    import threading
    import time

    sections = [
        f"# Section {i}\n" + (f"Unique enterprise metric {i} reached {i * 10} units in quarter {i}. " * 20)
        for i in range(1, 13)
    ]
    large_doc = "\n\n".join(sections)

    active = 0
    peak_active = 0
    lock = threading.Lock()

    def _tracked_chat(messages, temperature=0.2, operation="operation", response_format=None, **kwargs):
        nonlocal active, peak_active
        with lock:
            active += 1
            if active > peak_active:
                peak_active = active
        time.sleep(0.01)
        with lock:
            active -= 1
        return f"Synthesized output for {operation}."

    with patch("app.services.groq_service._call_groq_chat", side_effect=_tracked_chat):
        res = client.post(
            "/summarize-hierarchical",
            files={"file": ("large_12.txt", large_doc.encode("utf-8"), "text/plain")},
            data={"chunk_size": 1500, "length": "medium", "format": "paragraph"}
        )
        assert res.status_code == 200
        data = res.json()
        assert data["total_sections"] >= 8
        assert peak_active <= 2


def test_hierarchical_simulated_rate_limit_error_propagates_sanitized():
    """Verify simulated Groq RateLimitError in Map phase returns sanitized 500 and cleans uploads."""
    from groq import RateLimitError
    from unittest.mock import MagicMock
    from app.core.config import UPLOAD_DIR

    multi_doc = "\n\n".join(
        f"# Part {i}\n" + (f"Detailed operational report paragraph {i}. " * 30)
        for i in range(1, 6)
    )

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.headers = {"retry-after": "0.1"}
    rate_err = RateLimitError(message="Rate limit exceeded with key gsk_secret1234567890", response=mock_resp, body=None)

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = rate_err

    before_files = set(p.name for p in UPLOAD_DIR.iterdir()) if UPLOAD_DIR.exists() else set()

    now = [1000.0]
    clock_lock = __import__("threading").Lock()

    def _fake_monotonic():
        with clock_lock:
            return now[0]

    def _fake_sleep(seconds):
        with clock_lock:
            now[0] += seconds

    with patch("app.services.groq_service.get_groq_client", return_value=mock_client), \
         patch("time.monotonic", side_effect=_fake_monotonic), \
         patch("time.sleep", side_effect=_fake_sleep):
        res = client.post(
            "/summarize-hierarchical",
            files={"file": ("ratelimit.txt", multi_doc.encode("utf-8"), "text/plain")},
            data={"chunk_size": 1000}
        )

    assert res.status_code == 500
    detail = res.json()["detail"]
    assert "rate limit" in detail.lower()
    assert "gsk_" not in detail

    after_files = set(p.name for p in UPLOAD_DIR.iterdir()) if UPLOAD_DIR.exists() else set()
    assert after_files == before_files


def test_hierarchical_cooldown_paces_on_rate_limit_state():
    """Verify per-run rate_limit_state paces subsequent worker calls when cooldown is active."""
    import threading
    from unittest.mock import MagicMock
    from app.services.groq_service import _call_groq_chat

    now = [1000.0]
    sleeps = []

    def _fake_monotonic():
        return now[0]

    def _fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    mock_response = MagicMock()
    mock_response.choices = [MagicMock(message=MagicMock(content="Paced summary."))]
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_response

    state = {"lock": threading.Lock(), "until": 1002.0}
    with patch("app.services.groq_service.get_groq_client", return_value=mock_client), \
         patch("time.monotonic", side_effect=_fake_monotonic), \
         patch("time.sleep", side_effect=_fake_sleep):
        out = _call_groq_chat(
            messages=[{"role": "user", "content": "Test"}],
            operation="section 2 summarization",
            rate_limit_state=state
        )
        assert out == "Paced summary."
        assert len(sleeps) == 1
        assert sleeps[0] == 2.0


def test_hierarchical_worker_429_propagates_cooldown_to_other_worker():
    """Verify a 429 RateLimitError in one worker updates shared state so another worker respects cooldown."""
    import threading
    from groq import RateLimitError
    from unittest.mock import MagicMock
    from app.services.groq_service import _call_groq_chat

    now = [1000.0]
    worker2_sleeps = []

    def _fake_monotonic():
        return now[0]

    def _worker1_sleep(seconds):
        now[0] += seconds

    def _worker2_sleep(seconds):
        worker2_sleeps.append(seconds)
        now[0] += seconds

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.headers = {"retry-after": "2.0"}
    rate_err = RateLimitError(message="Rate limit exceeded", response=mock_resp, body=None)

    ok_response = MagicMock()
    ok_response.choices = [MagicMock(message=MagicMock(content="Recovered summary."))]

    worker1_client = MagicMock()
    worker1_client.chat.completions.create.side_effect = [rate_err, ok_response]

    worker2_client = MagicMock()
    worker2_client.chat.completions.create.return_value = ok_response

    state = {"lock": threading.Lock(), "until": 0.0}

    with patch("app.services.groq_service.get_groq_client", return_value=worker1_client), \
         patch("time.monotonic", side_effect=_fake_monotonic), \
         patch("time.sleep", side_effect=_worker1_sleep):
        out1 = _call_groq_chat(
            messages=[{"role": "user", "content": "Chunk 1"}],
            operation="section 1 summarization",
            rate_limit_state=state
        )
    assert out1 == "Recovered summary."
    assert state["until"] > 0.0

    # Simulate worker 2 entering immediately when worker 1 hit 429 (cooldown still 2s ahead)
    state["until"] = now[0] + 2.0
    with patch("app.services.groq_service.get_groq_client", return_value=worker2_client), \
         patch("time.monotonic", side_effect=_fake_monotonic), \
         patch("time.sleep", side_effect=_worker2_sleep):
        out2 = _call_groq_chat(
            messages=[{"role": "user", "content": "Chunk 2"}],
            operation="section 2 summarization",
            rate_limit_state=state
        )
    assert out2 == "Recovered summary."
    assert len(worker2_sleeps) == 1
    assert worker2_sleeps[0] >= 2.0


def test_hierarchical_max_workers_env_configuration_and_clamping(monkeypatch):
    """Verify HIERARCHICAL_MAX_WORKERS supports 1, 2, 4 and clamps 99 -> 4 (and invalid -> 2)."""
    import threading
    import time
    from app.services.groq_service import _get_hierarchical_max_workers, hierarchical_summarize

    for raw_val, expected in [("1", 1), ("2", 2), ("4", 4), ("99", 4), ("0", 1), ("invalid", 2)]:
        monkeypatch.setenv("HIERARCHICAL_MAX_WORKERS", raw_val)
        assert _get_hierarchical_max_workers() == expected

    sections = [
        f"# Section {i}\n" + (f"Enterprise metric {i} reached {i * 10} units. " * 20)
        for i in range(1, 9)
    ]
    doc_text = "\n\n".join(sections)

    for configured, expected_cap in [("1", 1), ("4", 4)]:
        monkeypatch.setenv("HIERARCHICAL_MAX_WORKERS", configured)
        active = 0
        peak_active = 0
        lock = threading.Lock()

        def _tracked_chat(messages, temperature=0.2, operation="operation", response_format=None, **kwargs):
            nonlocal active, peak_active
            with lock:
                active += 1
                if active > peak_active:
                    peak_active = active
            time.sleep(0.01)
            with lock:
                active -= 1
            return f"Summary for {operation}."

        with patch("app.services.groq_service._call_groq_chat", side_effect=_tracked_chat):
            result = hierarchical_summarize(doc_text, chunk_size=1500, length="short", format="paragraph")
        assert result["total_sections"] >= 4
        assert peak_active <= expected_cap


def test_hierarchical_cancels_pending_futures_on_chunk_failure(monkeypatch):
    """Verify pending Map futures are cancelled when a chunk fails in hierarchical_summarize."""
    import concurrent.futures
    import pytest
    from app.services.groq_service import hierarchical_summarize

    monkeypatch.setenv("HIERARCHICAL_MAX_WORKERS", "1")
    sections = [
        f"# Section {i}\n" + (f"Detailed operational paragraph {i}. " * 30)
        for i in range(1, 7)
    ]
    doc_text = "\n\n".join(sections)

    cancel_calls = 0
    original_cancel = concurrent.futures.Future.cancel

    def _spy_cancel(self):
        nonlocal cancel_calls
        cancel_calls += 1
        return original_cancel(self)

    with patch.object(concurrent.futures.Future, "cancel", _spy_cancel), \
         patch("app.services.groq_service._call_groq_chat", side_effect=RuntimeError("Simulated chunk failure")):
        with pytest.raises(RuntimeError, match="Simulated chunk failure"):
            hierarchical_summarize(doc_text, chunk_size=1000, length="short", format="paragraph")

    assert cancel_calls >= 1


def test_hierarchical_long_60s_cooldown_not_bypassed_at_15s():
    """Verify a 60s shared cooldown is enforced in full and not bypassed after 15s."""
    import threading
    from unittest.mock import MagicMock
    from app.services.groq_service import _call_groq_chat

    now = [1000.0]
    sleeps = []
    api_call_times = []

    def _fake_monotonic():
        return now[0]

    def _fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    mock_response = MagicMock()
    mock_response.choices = [MagicMock(message=MagicMock(content="Post-cooldown summary."))]

    def _fake_create(**kwargs):
        api_call_times.append(now[0])
        return mock_response

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = _fake_create

    state = {"lock": threading.Lock(), "until": 1060.0}
    with patch("app.services.groq_service.get_groq_client", return_value=mock_client), \
         patch("time.monotonic", side_effect=_fake_monotonic), \
         patch("time.sleep", side_effect=_fake_sleep):
        out = _call_groq_chat(
            messages=[{"role": "user", "content": "Test 60s cooldown"}],
            operation="section 1 summarization",
            rate_limit_state=state
        )

    assert out == "Post-cooldown summary."
    assert len(api_call_times) == 1
    assert api_call_times[0] >= 1060.0
    assert sum(sleeps) >= 60.0


def test_hierarchical_cooldown_sleeps_in_bounded_15s_chunks():
    """Verify long cooldowns sleep in <=15s intervals until the full deadline expires."""
    import threading
    from app.services.groq_service import _wait_for_rate_limit_cooldown

    now = [2000.0]
    sleeps = []

    def _fake_monotonic():
        return now[0]

    def _fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    state = {"lock": threading.Lock(), "until": 2047.0}
    with patch("time.monotonic", side_effect=_fake_monotonic), \
         patch("time.sleep", side_effect=_fake_sleep):
        _wait_for_rate_limit_cooldown(state, "section 3 summarization")

    assert len(sleeps) == 4
    assert all(0.0 < s <= 15.0 for s in sleeps)
    assert sleeps[:3] == [15.0, 15.0, 15.0]
    assert sleeps[3] == 2.0
    assert now[0] >= 2047.0


def test_hierarchical_concurrent_workers_respect_shared_cooldown_deadline():
    """Verify two concurrent workers sharing cooldown state neither call API early nor wake together."""
    import threading
    import time
    from unittest.mock import MagicMock
    from app.services.groq_service import _call_groq_chat

    deadline = time.monotonic() + 0.30
    state = {"lock": threading.Lock(), "until": deadline}
    barrier = threading.Barrier(2)
    call_records = []
    rec_lock = threading.Lock()

    def _fake_create(**kwargs):
        with rec_lock:
            call_records.append(time.monotonic())
        resp = MagicMock()
        resp.choices = [MagicMock(message=MagicMock(content="Concurrent summary."))]
        return resp

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = _fake_create

    def _worker(idx):
        barrier.wait(timeout=5.0)
        return _call_groq_chat(
            messages=[{"role": "user", "content": f"Worker {idx}"}],
            operation=f"section {idx} summarization",
            rate_limit_state=state
        )

    with patch("app.services.groq_service.get_groq_client", return_value=mock_client):
        t1 = threading.Thread(target=_worker, args=(1,))
        t2 = threading.Thread(target=_worker, args=(2,))
        t1.start()
        t2.start()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)

    assert len(call_records) == 2
    assert all(ts >= deadline for ts in call_records)
    assert abs(call_records[1] - call_records[0]) >= 0.04


def test_hierarchical_short_retry_after_cooldown_preserved():
    """Verify short Retry-After cooldown on RateLimitError still retries and succeeds cleanly."""
    import threading
    from groq import RateLimitError
    from unittest.mock import MagicMock
    from app.services.groq_service import _call_groq_chat

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.headers = {"retry-after": "0.15"}
    rate_err = RateLimitError(message="Rate limit exceeded", response=mock_resp, body=None)

    ok_response = MagicMock()
    ok_response.choices = [MagicMock(message=MagicMock(content="Short retry success."))]

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = [rate_err, ok_response]

    state = {"lock": threading.Lock(), "until": 0.0}
    with patch("app.services.groq_service.get_groq_client", return_value=mock_client):
        out = _call_groq_chat(
            messages=[{"role": "user", "content": "Short retry"}],
            operation="section 1 summarization",
            rate_limit_state=state
        )

    assert out == "Short retry success."
    assert state["until"] > 0.0
    assert mock_client.chat.completions.create.call_count == 2


def test_hierarchical_expired_cooldown_and_next_wakeup_do_not_delay_call():
    """Verify expired until and next_wakeup state do not delay subsequent independent calls."""
    import threading
    from app.services.groq_service import _wait_for_rate_limit_cooldown

    now = [1000.0]
    state = {"lock": threading.Lock(), "until": 990.0, "next_wakeup": 995.0}

    with patch("time.monotonic", side_effect=lambda: now[0]), \
         patch("time.sleep") as mock_sleep:
        _wait_for_rate_limit_cooldown(state, "section 4 summarization")

    assert mock_sleep.call_count == 0
    assert state["next_wakeup"] == 0.0

