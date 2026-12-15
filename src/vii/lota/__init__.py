"""Bit-plane AI-generation screening for images and video (LOTA-based).

This package adapts LOTA, an AI-generated image detector, and extends it
from single images to video by scoring sampled frames and aggregating
them with temporal statistics. Everything here runs locally: no provider
key, no network, no credits.

Source and citation (please keep this block intact):

    LOTA: Bit-Planes Guided AI-Generated Image Detection
    Hongsong Wang, Renxi Cheng, Yang Zhang, Chaolei Han, Jie Gui
    Southeast University, Nanjing, China
    Proceedings of the IEEE/CVF International Conference on Computer
    Vision (ICCV), October 2025, pages 17246-17255.
    Paper: https://openaccess.thecvf.com/content/ICCV2025/html/Wang_LOTA_Bit-Planes_Guided_AI-Generated_Image_Detection_ICCV_2025_paper.html
    arXiv: https://arxiv.org/abs/2510.14230
    Code: https://github.com/hongsong-wang/LOTA
    Upstream commit at integration time: 7e2a508201e773aef1a9627a0dda04dc8532c5ad
    License: MIT, Copyright (c) 2025 hongsongwang
    (full text in THIRD_PARTY_NOTICES.md at the repository root)

What was adapted from upstream (``bit_patch.py``, ``model.py``):

- Same detection idea: low-3-bit-plane noise image, maximum-gradient
  32x32 patch selection, ResNet-50 single-logit classifier.
- Deterministic patch sampling via an explicit seed (upstream uses
  unseeded random crops); reproducibility matters for evidence.
- NumPy + Pillow only for preprocessing (upstream needs OpenCV and
  torchvision); the classifier still needs PyTorch.
- New in VII: video support. Upstream scores one image; VII samples
  video frames, scores each, and aggregates them (mean, median,
  spread, share of AI-voting frames) with per-frame detail.

Score semantics (same as upstream ``test.py``): the network outputs one
logit per input; ``sigmoid(logit)`` is P(REAL), so ``ai_probability``
is ``1 - sigmoid(logit)``. Scores above 0.5 vote REAL, below vote AI.
"""
from __future__ import annotations

__all__ = ["assess_frames", "assess_video", "score_image"]


def __getattr__(name: str):
    if name in __all__:
        from vii.lota import detect as _detect

        return getattr(_detect, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
