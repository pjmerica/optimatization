"""Downloads: resumable, with an honest User-Agent and nothing personal in the request."""
from __future__ import annotations

import time
from pathlib import Path

import requests

from .config import UA


def download(url: str, dest: Path, retries: int = 5, chunk: int = 1 << 20) -> Path:
    """Download url to dest, resuming a partial .part file. Skips if dest already exists."""
    dest = Path(dest)
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(retries):
        have = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": UA}
        if have:
            headers["Range"] = f"bytes={have}-"
        try:
            with requests.get(url, headers=headers, stream=True, timeout=60) as r:
                if r.status_code == 416:          # already complete
                    break
                r.raise_for_status()
                mode = "ab" if (have and r.status_code == 206) else "wb"
                with open(part, mode) as f:
                    for b in r.iter_content(chunk):
                        f.write(b)
            break
        except (requests.RequestException, OSError):
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    part.replace(dest)
    return dest


def get_json(url: str, params: dict | None = None):
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    return r.json()
