"""Cross-platform hashing helpers for reproducible provenance records."""
from __future__ import annotations

import hashlib
from pathlib import Path


TEXT_SUFFIXES = {
    ".csv",
    ".json",
    ".md",
    ".py",
    ".txt",
    ".yaml",
    ".yml",
}


def portable_sha256(path: Path) -> str:
    """Hash text with LF line endings and binary files byte-for-byte.

    Git may check out the same text as LF on Linux/macOS and CRLF on Windows.
    Normalising only newline bytes keeps provenance stable across platforms while
    still detecting changes to the actual text.
    """
    data = path.read_bytes()
    if path.suffix.lower() in TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()
