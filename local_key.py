"""Read a single literal project setting. Never execute the file as a shell script."""

import os
import re
import tempfile
from pathlib import Path

SETTING = re.compile(r"^[ \t]*(?:export[ \t]+)?CRUSTDATA_API_KEY[ \t]*=(.*)$")


def valid(key):
    return 0 < len(key) <= 1024 and all(32 < ord(c) < 127 for c in key)


def read(path):
    if path.is_symlink() or not path.is_file():
        return ""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return ""
    for line in reversed(lines):
        match = SETTING.match(line)
        if match:
            key = match[1].strip()
            if len(key) >= 2 and key[0] in ("'", '"') and key[-1] == key[0]:
                key = key[1:-1]
            return key if valid(key) else ""
    return ""


def save(path, key):
    """Replace only this setting, preserving unrelated entries and the previous file on failure."""
    if not valid(key) or any(c in key for c in "'\"$#`\\"):
        raise ValueError("Use a plain API key without quotes or shell characters to save it locally.")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Cannot save to this .env. Use a regular file or connect for this session.")
    temp = None
    try:
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        lines = [line for line in before.splitlines() if not SETTING.match(line)]
        lines.append("CRUSTDATA_API_KEY=" + key)
        with tempfile.NamedTemporaryFile(
            mode="w", dir=path.parent, prefix=".env.", encoding="utf-8", delete=False
        ) as f:
            temp = Path(f.name)
            os.fchmod(f.fileno(), 0o600)
            f.write("\n".join(lines) + "\n")
        os.replace(temp, path)
    except (OSError, UnicodeError):
        raise ValueError(
            "Could not save .env. Check file permissions or connect for this session."
        ) from None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
