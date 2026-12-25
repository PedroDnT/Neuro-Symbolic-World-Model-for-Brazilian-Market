"""The rebuildable cache of round 1: CVM files, packages, notes PDFs and page images.

It is `.cache/pages/` under the repository root (gitignored), or the directory in the
environment variable ROUND1_CACHE. Nothing in it is committed.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

from src.data_ingestion.download import ROOT
from src.protocol import data_fetch_error

MODULE = "src/pages/cache.py"
STORE_DIR = ROOT / "store"
PAGES_DIR = STORE_DIR / "pages"
UNIVERSE_CSV = STORE_DIR / "universe_round1.csv"
CVM_HOSTS = {"dados.cvm.gov.br", "www.rad.cvm.gov.br"}
# A generic browser agent: the document server does not serve the agent of `requests`.
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}
MAX_DOWNLOAD_BYTES = 1 << 30


def cache_dir() -> Path:
    """The cache directory. Raise when it is inside store/, which is committed."""
    path = Path(os.environ.get("ROUND1_CACHE") or ROOT / ".cache" / "pages").resolve()
    if path.is_relative_to(STORE_DIR.resolve()):
        raise ValueError(f"the cache cannot be inside the committed store: {path}")
    return path


def fetch(url: str, dest: Path, retries: int = 4, timeout: int = 300) -> Path:
    """Return `dest`; download it over https first when it is not in the cache.

    Only the CVM hosts are allowed. A cut or failed download raises ERR_DATA_FETCH and
    leaves no file at `dest`. A refusal (HTTP 4xx, for example the block page of the server)
    is not retried and not worked around: the caller records it, and a later run asks again.
    """
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    parts = urlsplit(url)
    if parts.hostname not in CVM_HOSTS:
        raise ValueError(f"not a CVM address: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with requests.get(parts._replace(scheme="https").geturl(), headers=HEADERS, stream=True, timeout=timeout) as reply:
                reply.raise_for_status()
                size = 0
                with open(part, "wb") as handle:
                    for chunk in reply.iter_content(chunk_size=1 << 20):
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            raise ValueError(f"more than {MAX_DOWNLOAD_BYTES} bytes")
                        handle.write(chunk)
            expected = reply.headers.get("Content-Length")
            if size == 0 or (expected and "Content-Encoding" not in reply.headers and size != int(expected)):
                raise ValueError(f"cut download: {size} of {expected} bytes")
            part.replace(dest)
            return dest
        except (requests.RequestException, ValueError, OSError) as exc:
            last_error = exc
            part.unlink(missing_ok=True)
            if isinstance(exc, requests.HTTPError) and exc.response.status_code < 500:
                break
            if attempt + 1 < retries:
                time.sleep(2**attempt)
    raise data_fetch_error(MODULE, last_error) from last_error
