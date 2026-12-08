import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from requests import HTTPError
from youtube_transcript_api._errors import (
    AgeRestricted,
    InvalidVideoId,
    IpBlocked,
    NoTranscriptFound,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeRequestFailed,
)

backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from main import app
from app.services.youtube_service import (
    YouTubeAccessBlockedError,
    fetch_youtube_transcript,
)

client = TestClient(app)


def test_youtube_ip_blocked_raises_access_blocked_and_returns_503():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = IpBlocked("dQw4w9WgXcQ")

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        with pytest.raises(YouTubeAccessBlockedError) as exc_info:
            fetch_youtube_transcript("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        assert "blocking transcript requests" in str(exc_info.value).lower()
        assert "webshare" not in str(exc_info.value).lower()

        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert res.status_code == 503
        detail = res.json()["detail"]
        assert "blocking transcript requests" in detail.lower()
        assert "traceback" not in detail.lower()
        assert "github.com" not in detail.lower()


def test_youtube_request_blocked_raises_access_blocked_and_returns_503():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = RequestBlocked("dQw4w9WgXcQ")

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        with pytest.raises(YouTubeAccessBlockedError):
            fetch_youtube_transcript("https://youtu.be/dQw4w9WgXcQ")

        res = client.post(
            "/summarize-youtube",
            data={"url": "https://youtu.be/dQw4w9WgXcQ"},
        )
        assert res.status_code == 503
        assert "blocking transcript requests" in res.json()["detail"].lower()


def test_youtube_po_token_required_returns_503():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = PoTokenRequired("dQw4w9WgXcQ")

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert res.status_code == 503
        assert "blocking transcript requests" in res.json()["detail"].lower()


def test_youtube_ip_blocked_during_list_fallback_returns_503():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = NoTranscriptFound("dQw4w9WgXcQ", ["en"], MagicMock())
    mock_api.list.side_effect = IpBlocked("dQw4w9WgXcQ")

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        with pytest.raises(YouTubeAccessBlockedError):
            fetch_youtube_transcript("https://www.youtube.com/watch?v=dQw4w9WgXcQ")

        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert res.status_code == 503


@pytest.mark.parametrize(
    "exc_factory,expected_fragment",
    [
        (lambda: TranscriptsDisabled("dQw4w9WgXcQ"), "disabled"),
        (lambda: VideoUnavailable("dQw4w9WgXcQ"), "unavailable"),
        (lambda: AgeRestricted("dQw4w9WgXcQ"), "age-restricted"),
        (lambda: VideoUnplayable("dQw4w9WgXcQ", "Region locked", []), "unplayable"),
        (lambda: InvalidVideoId("dQw4w9WgXcQ"), "invalid youtube video id"),
    ],
)
def test_youtube_client_errors_return_400(exc_factory, expected_fragment):
    mock_api = MagicMock()
    mock_api.fetch.side_effect = exc_factory()

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert res.status_code == 400
        assert expected_fragment in res.json()["detail"].lower()


def test_youtube_no_transcript_found_returns_400():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = NoTranscriptFound("dQw4w9WgXcQ", ["en"], MagicMock())
    mock_api.list.return_value = []

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert res.status_code == 400
        assert "no transcripts" in res.json()["detail"].lower()


def test_youtube_request_failed_returns_500_without_internal_details():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = YouTubeRequestFailed(
        "dQw4w9WgXcQ", HTTPError("502 Bad Gateway from internal upstream host 10.0.0.5")
    )

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        res = client.post(
            "/summarize-youtube",
            data={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert res.status_code == 500
        detail = res.json()["detail"]
        assert "failed to communicate with youtube" in detail.lower()
        assert "10.0.0.5" not in detail


def test_youtube_transcript_cleaning_and_translation_fallback():
    mock_api = MagicMock()
    mock_api.fetch.side_effect = NoTranscriptFound("dQw4w9WgXcQ", ["en"], MagicMock())

    mock_candidate = MagicMock()
    mock_candidate.is_translatable = True
    mock_candidate.translate.return_value.fetch.return_value = SimpleNamespace(
        snippets=[
            SimpleNamespace(text="[Music] Hello everyone."),
            SimpleNamespace(text="Welcome to the demo. [Applause]"),
        ]
    )
    mock_api.list.return_value = [mock_candidate]

    with patch("app.services.youtube_service.YouTubeTranscriptApi", return_value=mock_api):
        transcript = fetch_youtube_transcript("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        assert transcript == "Hello everyone. Welcome to the demo."
