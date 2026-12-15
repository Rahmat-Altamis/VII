"""Pretrained LOTA weight resolution and download.

The weights are the upstream releases published in
https://github.com/hongsong-wang/LOTA (README "Evaluation" section).
VII never bundles them: the file is ~94 MB, so it resolves a local copy
or downloads one on demand into a git-ignored directory.

Lookup order: explicit path, ``VII_LOTA_WEIGHTS``, then
``data/weights/LOTA_scaling_patch32.pth`` under the working directory.
"""
from __future__ import annotations

import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_FILENAME = "LOTA_scaling_patch32.pth"
ENV_VAR = "VII_LOTA_WEIGHTS"

# Official upstream releases (Stable Diffusion 1.4 / 1.5 training
# subsets, scaling bit mode, 32px patches). IDs copied from the
# upstream README so downloads come from the authors' own files.
RELEASES = {
    "sd15": {"drive_id": "1ZY6pKYkLSWDKXoiCnPtgeFD5xs4VS5F0",
             "label": "Stable_Diffusion_v1.5"},
    "sd14": {"drive_id": "1KLKkdRhQxZGClAxo4yK8D90FXPVYw02y",
             "label": "Stable_Diffusion_v1.4"},
}
DEFAULT_RELEASE = "sd15"


def resolve_weights(explicit: str | Path | None = None,
                    weights_dir: str | Path | None = None) -> Path | None:
    """First existing weights file, or None when nothing is on disk."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_path = os.environ.get(ENV_VAR)
    if env_path:
        candidates.append(Path(env_path))
    base = Path(weights_dir) if weights_dir else Path("data") / "weights"
    candidates.append(base / DEFAULT_FILENAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _drive_confirm_token(first_body: bytes, headers) -> str | None:
    text = first_body[:200_000].decode("utf-8", "ignore")
    match = re.search(r"confirm=([0-9A-Za-z_\-]+)", text)
    if match:
        return match.group(1)
    for cookie in str(headers.get("Set-Cookie", "")).split(";"):
        cookie = cookie.strip()
        if cookie.startswith("download_warning_"):
            return cookie.split("=", 1)[1]
    return None


def download_weights(dest: str | Path, release: str = DEFAULT_RELEASE,
                     timeout_s: int = 600) -> Path:
    """Download an upstream release to ``dest``. Returns the file path."""
    if release not in RELEASES:
        raise ValueError(f"unknown release {release!r}; "
                         f"expected one of {sorted(RELEASES)}")
    drive_id = RELEASES[release]["drive_id"]
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor())
    base = ("https://drive.google.com/uc?export=download&id="
            + urllib.parse.quote(drive_id))
    with opener.open(base, timeout=timeout_s) as resp:
        first = resp.read()
        token = _drive_confirm_token(first, resp.headers)
        if token is None:
            payload, looks_like_file = first, first[:4] != b"<htm"
            if looks_like_file:
                dest.write_bytes(payload)
                return dest
            raise RuntimeError("Google Drive refused the download "
                               "(no confirm token and no file payload)")
        url = base + "&confirm=" + urllib.parse.quote(token)
    with opener.open(url, timeout=timeout_s) as resp:
        with open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
    if dest.stat().st_size < 10_000_000:
        dest.unlink(missing_ok=True)
        raise RuntimeError("downloaded file is too small; the Google Drive "
                           "link probably returned an error page")
    return dest
