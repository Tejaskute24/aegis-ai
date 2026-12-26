"""Hand-written upload validation using allowlists and magic bytes (decision C6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

AUDIO_EXTENSIONS: frozenset[str] = frozenset({".wav", ".mp3"})
VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4"})
IMAGE_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".webp"})
ALLOWED_MEDIA_EXTENSIONS: frozenset[str] = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS | IMAGE_EXTENSIONS


class UploadValidationError(ValueError):
    """Raised when an uploaded file fails extension, size, or magic-byte checks."""

    def __init__(self, message: str, status_code: int = 400, code: str = "INVALID_UPLOAD") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


@dataclass(frozen=True)
class ValidatedUpload:
    """Metadata produced after successful validation."""

    safe_filename: str
    extension: str
    size_bytes: int
    content_type: str


def _is_wav(header: bytes) -> bool:
    return len(header) >= 12 and header[0:4] == b"RIFF" and header[8:12] == b"WAVE"


def _is_mp3(header: bytes) -> bool:
    if len(header) < 3:
        return False
    if header[0:3] == b"ID3":
        return True
    # MPEG Audio Frame Sync (0xFF followed by 0xE0..0xFF)
    return header[0] == 0xFF and (header[1] & 0xE0) == 0xE0


def _is_mp4(header: bytes) -> bool:
    return len(header) >= 12 and header[4:8] == b"ftyp"


def _is_jpeg(header: bytes) -> bool:
    return len(header) >= 3 and header[0:3] == b"\xff\xd8\xff"


def _is_png(header: bytes) -> bool:
    return len(header) >= 8 and header[0:8] == b"\x89PNG\r\n\x1a\n"


def _is_webp(header: bytes) -> bool:
    return len(header) >= 12 and header[0:4] == b"RIFF" and header[8:12] == b"WEBP"


def _looks_like_executable(header: bytes) -> bool:
    return header.startswith((b"MZ", b"\x7fELF", b"\xfe\xed\xfa", b"\xca\xfe\xba\xbe"))


def validate_upload(
    original_filename: str | None,
    content: bytes,
    allowed_extensions: frozenset[str],
    max_mb: float,
) -> ValidatedUpload:
    """Validate extension, size limit, and magic bytes; return UUID-renamed metadata."""
    if not original_filename:
        raise UploadValidationError("Filename is required.")

    # Never trust client directory components or MIME headers
    ext = Path(original_filename).suffix.lower()
    if ext not in allowed_extensions:
        raise UploadValidationError(
            f"Unsupported file extension '{ext or '(none)'}'. Allowed: {sorted(allowed_extensions)}"
        )

    size_bytes = len(content)
    if size_bytes == 0:
        raise UploadValidationError("Uploaded file is empty.")

    max_bytes = int(max_mb * 1024 * 1024)
    if size_bytes > max_bytes:
        raise UploadValidationError(
            f"File exceeds maximum size of {max_mb} MB.",
            status_code=413,
            code="FILE_TOO_LARGE",
        )

    header = content[:32]
    if _looks_like_executable(header):
        raise UploadValidationError("Executable content is not allowed.")

    if ext == ".wav":
        if not _is_wav(header):
            raise UploadValidationError("File content does not match WAV signature.")
        content_type = "audio/wav"
    elif ext == ".mp3":
        if not _is_mp3(header):
            raise UploadValidationError("File content does not match MP3 signature.")
        content_type = "audio/mpeg"
    elif ext == ".mp4":
        if not _is_mp4(header):
            raise UploadValidationError("File content does not match MP4 signature.")
        content_type = "video/mp4"
    elif ext in {".jpg", ".jpeg"}:
        if not _is_jpeg(header):
            raise UploadValidationError("File content does not match JPEG signature.")
        content_type = "image/jpeg"
    elif ext == ".png":
        if not _is_png(header):
            raise UploadValidationError("File content does not match PNG signature.")
        content_type = "image/png"
    elif ext == ".webp":
        if not _is_webp(header):
            raise UploadValidationError("File content does not match WebP signature.")
        content_type = "image/webp"
    else:
        raise UploadValidationError(f"No signature validator for extension '{ext}'.")

    return ValidatedUpload(
        safe_filename=f"{uuid.uuid4()}{ext}",
        extension=ext,
        size_bytes=size_bytes,
        content_type=content_type,
    )
