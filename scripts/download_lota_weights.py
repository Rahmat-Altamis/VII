#!/usr/bin/env python3
"""Download upstream LOTA pretrained weights into data/weights/.

The weights are published by the LOTA authors (see
https://github.com/hongsong-wang/LOTA, README "Evaluation" section)
and are too large (~94 MB) to bundle with the repository. This script
fetches the Google Drive release and stores it where VII looks for it
by default. Nothing else in VII needs the network for this: pass
--release sd14 for the Stable Diffusion 1.4 variant.

Usage:
    python scripts/download_lota_weights.py
    python scripts/download_lota_weights.py --release sd14 --dest /tmp/lota.pth
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from vii.lota.weights import DEFAULT_FILENAME, DEFAULT_RELEASE, RELEASES, download_weights  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download upstream LOTA weights.")
    parser.add_argument("--release", default=DEFAULT_RELEASE,
                        choices=sorted(RELEASES),
                        help="Upstream training subset (default: %(default)s).")
    parser.add_argument("--dest", default=None,
                        help="Destination file (default: "
                             "data/weights/LOTA_scaling_patch32.pth).")
    args = parser.parse_args(argv)
    dest = Path(args.dest) if args.dest else (
        Path.cwd() / "data" / "weights" / DEFAULT_FILENAME)
    label = RELEASES[args.release]["label"]
    print(f"Downloading LOTA weights ({label}) to {dest} ...")
    try:
        path = download_weights(dest, release=args.release)
    except Exception as e:
        print(f"Download failed: {type(e).__name__}: {e}", file=sys.stderr)
        print("If Google Drive blocks automated downloads, fetch the file "
              "manually from the links in docs/LOTA.md and place it at "
              f"{dest}, or point VII_LOTA_WEIGHTS at it.", file=sys.stderr)
        return 1
    size_mb = path.stat().st_size / (1024 * 1024)
    print(f"Saved {path} ({size_mb:.1f} MB).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
