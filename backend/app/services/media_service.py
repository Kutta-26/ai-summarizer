import os
import subprocess
import tempfile
import sys
import types
import time
import wave

from app.core.config import WHISPER_MODEL_SIZE, WHISPER_CACHE_DIR
from app.core.logging_config import get_logger

logger = get_logger("media")


class MediaResourceUnavailableError(RuntimeError):
    """Raised when media processing dependencies (FFmpeg/Whisper/RAM) are unavailable."""
    pass


# ============================================================
# CONFIGURATION
# ============================================================

ALLOWED_MEDIA_EXTENSIONS = {
    ".mp3",
    ".wav",
    ".m4a",
    ".mp4",
    ".mkv",
    ".mov",
    ".webm",
    ".avi",
    ".flac",
    ".ogg",
}


# ============================================================
# WHISPER MODEL & ROBUST AUDIO BACKEND
# ============================================================

_whisper_model = None


def _ensure_whisper_audio_backend():
    """
    Ensures faster-whisper audio decoding works even on environments where
    PyAV (av) is blocked by OS code-integrity policies (e.g. Windows Smart App Control).
    Uses the system's verified FFmpeg CLI to decode media into 16kHz mono float32 waveforms.
    """
    try:
        import av  # Check if PyAV can be imported normally
    except Exception:
        # PyAV DLL load blocked or unavailable: stub av and provide ffmpeg fallback
        if "av" not in sys.modules:
            dummy_av = types.ModuleType("av")
            dummy_av.audio = types.ModuleType("audio")
            dummy_av.audio.resampler = types.ModuleType("resampler")
            sys.modules["av"] = dummy_av
            sys.modules["av.audio"] = dummy_av.audio
            sys.modules["av.audio.resampler"] = dummy_av.audio.resampler

        import numpy as np
        import faster_whisper.audio
        import faster_whisper.transcribe

        def ffmpeg_decode(input_file, sampling_rate=16000, split_stereo=False):
            cmd = [
                "ffmpeg",
                "-nostdin",
                "-threads", "0",
                "-i", str(input_file),
                "-f", "s16le",
                "-ac", "1",
                "-acodec", "pcm_s16le",
                "-ar", str(sampling_rate),
                "-"
            ]
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True
            )
            return np.frombuffer(proc.stdout, np.int16).flatten().astype(np.float32) / 32768.0

        faster_whisper.audio.decode_audio = ffmpeg_decode
        faster_whisper.transcribe.decode_audio = ffmpeg_decode


def get_whisper_model():
    """
    Load the Whisper model only when it is first needed.

    Keeping the model lazy-loaded prevents the application
    from loading Whisper during every server startup.
    """
    global _whisper_model

    if _whisper_model is None:
        try:
            _ensure_whisper_audio_backend()
            from faster_whisper import WhisperModel
            _whisper_model = WhisperModel(
                WHISPER_MODEL_SIZE,
                device="cpu",
                compute_type="int8",
                download_root=WHISPER_CACHE_DIR
            )
        except MemoryError as e:
            logger.error(f"Insufficient memory initializing Whisper speech model ({WHISPER_MODEL_SIZE}): {e}")
            raise MediaResourceUnavailableError(
                "Insufficient server memory to load the speech transcription model on this hosting tier."
            ) from e
        except Exception as e:
            logger.error(f"Failed to initialize local Whisper speech model ({WHISPER_MODEL_SIZE}): {e}")
            raise MediaResourceUnavailableError(
                f"Speech transcription model ({WHISPER_MODEL_SIZE}) is currently unavailable on this server."
            ) from e

    return _whisper_model



# ============================================================
# MEDIA FILE VALIDATION
# ============================================================

def validate_media_file(filename: str):
    """
    Validate the uploaded audio/video file extension and sanitize filename.
    Rejects null bytes, CRLF control characters, and enforces allowed media formats.
    """

    if not filename or not filename.strip():
        raise ValueError(
            "No media filename was provided."
        )

    if "\0" in filename or "%00" in filename.lower() or "\r" in filename or "\n" in filename or "%0d" in filename.lower() or "%0a" in filename.lower():
        raise ValueError(
            "Filename contains invalid characters."
        )

    raw_name = filename.strip()

    safe_name = os.path.basename(raw_name.replace("\\", "/"))
    extension = os.path.splitext(safe_name)[1].lower()

    if extension not in ALLOWED_MEDIA_EXTENSIONS:

        supported = ", ".join(
            sorted(ALLOWED_MEDIA_EXTENSIONS)
        )

        raise ValueError(
            f"Unsupported media format '{extension}'. "
            f"Supported formats are: {supported}."
        )

    return extension


# ============================================================
# EXTRACT AUDIO USING FFMPEG
# ============================================================

def _extract_audio_with_pyav(media_path: str, audio_path: str) -> str:
    """
    Extract 16 kHz mono PCM16 WAV audio using PyAV (bundled FFmpeg libraries).
    Used as a fallback when the external ffmpeg CLI binary is missing or blocked by OS policy.
    """
    try:
        import av
    except Exception as e:
        if os.path.exists(audio_path):
            os.remove(audio_path)
        raise MediaResourceUnavailableError(
            "FFmpeg was not found on the server and PyAV audio extraction is unavailable."
        ) from e

    try:
        start_t = time.perf_counter()
        logger.info("Starting PyAV fallback audio extraction...")
        with av.open(media_path) as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise ValueError("The uploaded video file does not contain an audio stream.")

            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            pcm_chunks = []
            for frame in container.decode(audio=0):
                for resampled in resampler.resample(frame):
                    pcm_chunks.append(resampled.to_ndarray().tobytes())

            # Flush resampler buffer
            for resampled in resampler.resample(None):
                pcm_chunks.append(resampled.to_ndarray().tobytes())

        pcm_bytes = b"".join(pcm_chunks)
        if not pcm_bytes:
            raise RuntimeError("The extracted audio file is empty.")

        with wave.open(audio_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm_bytes)

        elapsed = time.perf_counter() - start_t
        logger.info(
            f"PyAV audio extraction completed in {elapsed * 1000.0:.1f}ms ({os.path.getsize(audio_path)} bytes)"
        )
        return audio_path

    except ValueError:
        if os.path.exists(audio_path):
            os.remove(audio_path)
        raise
    except RuntimeError:
        if os.path.exists(audio_path):
            os.remove(audio_path)
        raise
    except Exception as e:
        if os.path.exists(audio_path):
            os.remove(audio_path)
        err_name = type(e).__name__.lower()
        if "invaliddata" in err_name or "eof" in err_name:
            raise ValueError("The uploaded media file appears to be corrupted or unreadable.") from e
        logger.warning(f"PyAV audio extraction failed ({type(e).__name__}): {e}")
        raise RuntimeError(
            "Failed to extract audio from the media file. Please verify the media file is not corrupted."
        ) from e


def extract_audio(media_path: str) -> str:
    """
    Extract audio from an audio/video file using FFmpeg (with PyAV library fallback).

    Returns:
        Path to the temporary WAV audio file.
    """

    if not os.path.exists(media_path):

        raise FileNotFoundError(
            "Media file was not found."
        )

    with tempfile.NamedTemporaryFile(
        suffix=".wav",
        delete=False
    ) as temp_wav:
        audio_path = temp_wav.name

    command = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-y",
        "-i",
        media_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        audio_path
    ]

    try:
        start_t = time.perf_counter()
        logger.info("Starting FFmpeg audio extraction...")
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120
        )

        if result.returncode != 0:

            if os.path.exists(audio_path):
                os.remove(audio_path)

            stderr_text = result.stderr.strip()
            stderr_lower = stderr_text.lower()
            logger.warning(f"FFmpeg audio extraction failed (code {result.returncode}): {stderr_text[:300]}")

            if (
                "does not contain any stream" in stderr_lower
                or "matches no streams" in stderr_lower
                or "stream map" in stderr_lower
            ):
                raise ValueError(
                    "The uploaded video file does not contain an audio stream."
                )

            if "invalid data found" in stderr_lower or "moov atom not found" in stderr_lower:
                raise ValueError(
                    "The uploaded media file appears to be corrupted or unreadable."
                )

            raise RuntimeError(
                "FFmpeg failed to extract audio from the media file. "
                "Please verify the media file is not corrupted."
            )

        if not os.path.exists(audio_path):

            raise RuntimeError(
                "FFmpeg completed but no audio file was produced."
            )

        if os.path.getsize(audio_path) == 0:

            os.remove(audio_path)

            raise RuntimeError(
                "The extracted audio file is empty."
            )

        elapsed = time.perf_counter() - start_t
        logger.info(f"FFmpeg audio extraction completed in {elapsed * 1000.0:.1f}ms ({os.path.getsize(audio_path)} bytes)")
        return audio_path

    except subprocess.TimeoutExpired as e:

        if os.path.exists(audio_path):
            os.remove(audio_path)

        raise RuntimeError(
            "Audio extraction timed out after 120 seconds."
        ) from e

    except (FileNotFoundError, PermissionError, OSError) as e:
        logger.warning(f"FFmpeg CLI unavailable ({type(e).__name__}); attempting PyAV fallback extraction.")
        return _extract_audio_with_pyav(media_path, audio_path)


# ============================================================
# TRANSCRIBE AUDIO USING WHISPER
# ============================================================

def transcribe_audio(audio_path: str) -> str:
    """
    Transcribe an audio file using faster-whisper.
    """

    if not os.path.exists(audio_path):

        raise FileNotFoundError(
            "Audio file was not found."
        )

    model = get_whisper_model()

    start_t = time.perf_counter()
    logger.info("Starting Whisper audio transcription...")

    try:

        segments, info = model.transcribe(
            audio_path,
            beam_size=5,
            vad_filter=True
        )

        transcript_parts = []

        for segment in segments:

            text = segment.text.strip()

            if text:
                transcript_parts.append(text)

        transcript = " ".join(
            transcript_parts
        ).strip()

        if not transcript:

            raise ValueError(
                "Whisper did not detect any speech "
                "in the media file."
            )

        elapsed = time.perf_counter() - start_t
        logger.info(
            f"Whisper transcription completed in {elapsed * 1000.0:.1f}ms "
            f"(language: {getattr(info, 'language', 'unknown')}, segments: {len(transcript_parts)})"
        )
        return transcript

    except ValueError:
        raise
    except MediaResourceUnavailableError:
        raise
    except MemoryError as e:
        logger.error(f"Insufficient memory during Whisper audio transcription: {e}")
        raise MediaResourceUnavailableError(
            "Insufficient server memory to transcribe this media file on the current hosting tier."
        ) from e
    except Exception as e:
        logger.error(f"Whisper audio transcription failed: {e}")
        raise RuntimeError(
            "Audio transcription failed while processing the media stream."
        ) from e


# ============================================================
# MEDIA → TRANSCRIPT
# ============================================================

def transcribe_media(media_path: str) -> str:
    """
    Convert an audio/video file into a text transcript.

    For video files:
        Video → FFmpeg → Audio → Whisper → Transcript

    For audio files:
        Audio → Whisper → Transcript
    """

    extension = os.path.splitext(
        media_path
    )[1].lower()

    audio_path = None

    try:

        # ----------------------------------------------------
        # Video formats need FFmpeg audio extraction
        # ----------------------------------------------------

        video_extensions = {
            ".mp4",
            ".mkv",
            ".mov",
            ".webm",
            ".avi"
        }

        if extension in video_extensions:

            audio_path = extract_audio(
                media_path
            )

        else:

            # ------------------------------------------------
            # Audio files can be sent directly to Whisper
            # ------------------------------------------------

            audio_path = media_path

        # ----------------------------------------------------
        # Transcribe audio
        # ----------------------------------------------------

        transcript = transcribe_audio(
            audio_path
        )

        return transcript

    finally:

        # ----------------------------------------------------
        # Delete temporary extracted audio
        # ----------------------------------------------------

        if (
            audio_path
            and audio_path != media_path
            and os.path.exists(audio_path)
        ):
            try:
                os.remove(audio_path)
                logger.info(f"Cleaned up temporary extracted audio file: {os.path.basename(audio_path)}")
            except OSError as e:
                logger.warning(f"Failed to remove temporary audio file {audio_path}: {e}")