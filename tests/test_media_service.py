import os
import sys
import wave
import subprocess
from pathlib import Path
from unittest.mock import patch, MagicMock

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient

backend_dir = Path(__file__).resolve().parent.parent / "backend"
root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from main import app
from app.core.config import UPLOAD_DIR
from app.services.media_service import (
    MediaResourceUnavailableError,
    extract_audio,
    transcribe_audio,
    transcribe_media,
    validate_media_file,
)

client = TestClient(app)


def _create_test_video(
    out_path: Path,
    vcodec: str = "mpeg4",
    acodec: str = "aac",
    audio_source: Path | None = None,
    silent_audio_seconds: float = 0.0,
) -> Path:
    """Create a real container video fixture using PyAV."""
    with av.open(str(out_path), "w") as out_c:
        vstream = out_c.add_stream(vcodec, rate=2)
        vstream.width = 64
        vstream.height = 64
        vstream.pix_fmt = "yuv420p"

        astream = None
        if audio_source is not None or silent_audio_seconds > 0:
            astream = out_c.add_stream(acodec, rate=16000, layout="mono")

        for i in range(4):
            frame = av.VideoFrame.from_ndarray(
                np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24"
            )
            frame.pts = i
            for pkt in vstream.encode(frame):
                out_c.mux(pkt)
        for pkt in vstream.encode(None):
            out_c.mux(pkt)

        if audio_source is not None and astream is not None:
            with av.open(str(audio_source)) as in_c:
                in_astream = in_c.streams.audio[0]
                resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
                for frame in in_c.decode(in_astream):
                    for rframe in resampler.resample(frame):
                        rframe.pts = None
                        for pkt in astream.encode(rframe):
                            out_c.mux(pkt)
                for pkt in astream.encode(None):
                    out_c.mux(pkt)
        elif silent_audio_seconds > 0 and astream is not None:
            total_samples = int(16000 * silent_audio_seconds)
            samples = np.zeros((1, total_samples), dtype=np.float32)
            aframe = av.AudioFrame.from_ndarray(samples, format="fltp", layout="mono")
            aframe.sample_rate = 16000
            aframe.pts = 0
            for pkt in astream.encode(aframe):
                out_c.mux(pkt)
            for pkt in astream.encode(None):
                out_c.mux(pkt)

    return out_path


def test_extract_audio_from_spoken_mp4_and_avi(tmp_path):
    voice_mp3 = root_dir / "voice_test.mp3"
    assert voice_mp3.exists(), "Expected root voice_test.mp3 fixture to exist"

    mp4_path = _create_test_video(tmp_path / "spoken.mp4", "mpeg4", "aac", audio_source=voice_mp3)
    avi_path = _create_test_video(tmp_path / "spoken.avi", "mpeg4", "mp3", audio_source=voice_mp3)

    for video_path in (mp4_path, avi_path):
        wav_path = extract_audio(str(video_path))
        try:
            assert os.path.exists(wav_path)
            assert os.path.getsize(wav_path) > 10000
            with wave.open(wav_path, "rb") as wf:
                assert wf.getnchannels() == 1
                assert wf.getsampwidth() == 2
                assert wf.getframerate() == 16000
                assert wf.getnframes() > 16000 * 5
        finally:
            if os.path.exists(wav_path):
                os.remove(wav_path)


def test_extract_audio_video_without_audio_stream_raises_value_error(tmp_path):
    no_audio_mp4 = _create_test_video(tmp_path / "no_audio.mp4", "mpeg4", "aac", audio_source=None)

    with pytest.raises(ValueError, match="does not contain an audio stream"):
        extract_audio(str(no_audio_mp4))


def test_summarize_media_video_without_audio_stream_returns_400(tmp_path):
    no_audio_mp4 = _create_test_video(tmp_path / "no_audio.mp4", "mpeg4", "aac", audio_source=None)
    initial_files = set(os.listdir(UPLOAD_DIR))

    with open(no_audio_mp4, "rb") as f:
        res = client.post(
            "/summarize-media",
            files={"file": ("no_audio.mp4", f, "video/mp4")},
            data={"length": "short", "format": "paragraph"},
        )

    assert res.status_code == 400
    assert "does not contain an audio stream" in res.json()["detail"].lower()
    assert set(os.listdir(UPLOAD_DIR)) == initial_files


def test_extract_audio_ffmpeg_stderr_mapping_for_no_stream_and_corrupt(tmp_path):
    dummy = tmp_path / "sample.mp4"
    dummy.write_bytes(b"not-a-real-mp4")

    no_stream_proc = MagicMock(returncode=1, stderr="Output file #0 does not contain any stream")
    with patch("subprocess.run", return_value=no_stream_proc):
        with pytest.raises(ValueError, match="does not contain an audio stream"):
            extract_audio(str(dummy))

    corrupt_proc = MagicMock(returncode=1, stderr="sample.mp4: Invalid data found when processing input")
    with patch("subprocess.run", return_value=corrupt_proc):
        with pytest.raises(ValueError, match="corrupted or unreadable"):
            extract_audio(str(dummy))

    generic_proc = MagicMock(returncode=1, stderr="Unknown internal error")
    with patch("subprocess.run", return_value=generic_proc):
        with pytest.raises(RuntimeError, match="FFmpeg failed to extract audio"):
            extract_audio(str(dummy))


def test_extract_audio_unavailable_when_ffmpeg_and_pyav_missing(tmp_path):
    dummy = tmp_path / "sample.mp4"
    dummy.write_bytes(b"dummy")

    with patch("subprocess.run", side_effect=FileNotFoundError("ffmpeg not found")), \
         patch.dict(sys.modules, {"av": None}):
        with pytest.raises(MediaResourceUnavailableError):
            extract_audio(str(dummy))


def test_spoken_mp4_and_avi_local_whisper_transcription_if_cached(tmp_path, monkeypatch):
    """
    Validate full video -> audio extraction -> Whisper transcription pipeline locally
    using the locally cached Whisper model when available (no network calls).
    """
    hf_hub = Path.home() / ".cache" / "huggingface" / "hub" / "models--Systran--faster-whisper-small"
    if not hf_hub.exists():
        pytest.skip("Local Whisper cache not present; skipping offline Whisper transcription check.")

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    voice_mp3 = root_dir / "voice_test.mp3"
    mp4_path = _create_test_video(tmp_path / "spoken.mp4", "mpeg4", "aac", audio_source=voice_mp3)
    avi_path = _create_test_video(tmp_path / "spoken.avi", "mpeg4", "mp3", audio_source=voice_mp3)

    for video_path in (mp4_path, avi_path):
        transcript = transcribe_media(str(video_path))
        assert len(transcript) > 20
        assert "artificial intelligence" in transcript.lower()

    # Also validate silent video returns ValueError (no speech) -> HTTP 400
    silent_mp4 = _create_test_video(tmp_path / "silent.mp4", "mpeg4", "aac", silent_audio_seconds=2.0)
    with pytest.raises(ValueError, match="did not detect any speech"):
        transcribe_media(str(silent_mp4))


def test_validate_media_file_limits_and_formats():
    for ext in (".mp3", ".wav", ".m4a", ".mp4", ".mkv", ".mov", ".webm", ".avi", ".flac", ".ogg"):
        assert validate_media_file(f"clip{ext}") == ext
    with pytest.raises(ValueError, match="Unsupported media format"):
        validate_media_file("clip.txt")
