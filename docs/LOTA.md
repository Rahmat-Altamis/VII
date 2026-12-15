# LOTA bit-plane screening in VII

VII adapts [LOTA](https://github.com/hongsong-wang/LOTA) ("Bit-Planes
Guided AI-Generated Image Detection", Wang et al., ICCV 2025) as a
local, offline AI-generation screen, and extends it from still images
to video. If you use this feature in published work, cite the LOTA
paper, not VII:

```bibtex
@InProceedings{Wang_2025_ICCV,
    author    = {Wang, Hongsong and Cheng, Renxi and Zhang, Yang
                 and Han, Chaolei and Gui, Jie},
    title     = {LOTA: Bit-Planes Guided AI-Generated Image Detection},
    booktitle = {Proceedings of the IEEE/CVF International Conference
                 on Computer Vision (ICCV)},
    month     = {October},
    year      = {2025},
    pages     = {17246-17255}
}
```

Paper: <https://openaccess.thecvf.com/content/ICCV2025/html/Wang_LOTA_Bit-Planes_Guided_AI-Generated_Image_Detection_ICCV_2025_paper.html>
Code: <https://github.com/hongsong-wang/LOTA> (MIT, Copyright (c) 2025
hongsongwang; full text in `THIRD_PARTY_NOTICES.md`).

## How it works

1. Every frame is reduced to its low 3 bit-planes per channel, scaled
   to 0..255 (the "scaling" bit mode).
2. 64 random 32x32 crops are drawn; the one with the largest gradient
   energy (the maximum-gradient patch) is kept and resized to 256x256.
3. A ResNet-50 single-logit classifier scores the patch.
   `sigmoid(logit)` is P(REAL), so scores above 0.5 vote REAL and
   below vote AI-generated. `ai_probability` is `1 - sigmoid(logit)`.

For video (the VII extension; upstream LOTA only scores single
images), frames are sampled uniformly as lossless PNG, scored
individually with a deterministic per-frame seed, and aggregated into
mean, median, spread, min/max, and the share of AI-voting frames, with
per-frame timestamps kept in the result.

## Setup

Install the extra (online only; torch wheels are too large for the
offline wheelhouse) and fetch the ~94 MB upstream weights:

```text
pip install -e ".[lota]"
python scripts/download_lota_weights.py
```

Weights resolve in this order: explicit `--weights` path, the
`VII_LOTA_WEIGHTS` environment variable, then
`data/weights/LOTA_scaling_patch32.pth` (git-ignored). Two upstream
releases exist (`sd15` default, `sd14`); both come from the authors'
Google Drive links in the upstream README. If Drive blocks automated
downloads, fetch the file manually from those links and point
`VII_LOTA_WEIGHTS` at it.

## Use

```text
vii lota photo.png
vii lota clip.mp4 --frames 8 --fps 0.5
vii lota clip.mp4 --json > lota.json
```

Exit codes mirror `vii check`: 0 success, 2 bad input, 3 LOTA
unavailable (no torch or no weights). No provider key is needed; the
screen never touches the network.

`vii check --quick` (and the TUI fast screen) also runs LOTA over
fresh PNG frames when torch and weights are present, and reports
`unavailable` otherwise. It never slows the pre-screen when the
pieces are missing.

## Known limitation: recompression destroys the signal

LOTA detects generator fingerprints in the low bits. Any lossy pixel
step erases them, and the frame then votes REAL with high confidence.
Measured during integration (AI images that score AI 1.0 as PNG):

| Pipeline step after the PNG | Frame vote |
|---|---|
| JPEG re-save at quality 95 | REAL 1.0 |
| H.264, even CRF 0 with YUV420 | REAL 1.0 |
| Bit-preserving video (PNG codec) | AI 1.0 |

In practice, nearly all video in the wild is H.264/H.265/VP9, so
VII guards the output instead of trusting it. Every result carries
`signal_quality` (`"full"` for lossless PNG/BMP stills and lossless
video codecs such as PNG, FFV1, or rawvideo; `"degraded"` for
JPEG/WebP/GIF, lossy codecs, and anything unprobed) plus a guarded
`verdict`: on degraded signals a REAL-leaning result becomes
`"inconclusive"` instead of `"real"`, while an AI vote stays
informative. The raw classifier `vote` is still reported for
transparency. VII also samples PNG (never JPEG) to avoid adding
damage, but it cannot undo the codec's. The lossless image path keeps
the full upstream accuracy (98.9% on GenImage stills as reported by
the authors; 50/50 on VII's local AI-art sample).

## Files

- `src/vii/lota/preprocess.py`: bit-plane patch extraction (adapted
  from upstream `bit_patch.py`; deterministic seeds, NumPy + Pillow).
- `src/vii/lota/model.py`: ResNet-50 classifier (adapted from
  upstream `model.py`; architecture unchanged so upstream weights
  load strictly).
- `src/vii/lota/detect.py`: image scoring and the video extension.
- `src/vii/lota/weights.py`: weight resolution and download helper.
- `scripts/download_lota_weights.py`: weight fetcher.
- `tests/test_lota.py`: preprocessing, aggregation (stubbed
  classifier), weights, CLI, and `quick_look` wiring.
