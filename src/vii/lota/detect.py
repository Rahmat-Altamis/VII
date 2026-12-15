"""Image scoring plus the VII video extension of LOTA.

Upstream LOTA scores one still image. VII extends it to video: sample
frames uniformly, score each with the bit-plane classifier, and
aggregate into a video-level screening with per-frame detail. All local,
all deterministic given a seed.

Conventions mirror ``vii.integrity.ai_detection``: ``ai_probability``
is the mean AI vote across judged frames, failures are recorded per
frame instead of dropped, and missing dependencies report
``unavailable`` instead of raising.
"""
from __future__ import annotations

import importlib.util
import statistics
import tempfile
from pathlib import Path
from typing import Any

from vii.lota.preprocess import preprocess
from vii.lota.weights import ENV_VAR, resolve_weights

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

# Containers/codecs whose quantization destroys the low-bit signal.
# A REAL vote on these means "signal absent", not "image is real".
LOSSY_IMAGE_EXTS = {".jpg", ".jpeg", ".webp", ".gif"}
LOSSLESS_VIDEO_CODECS = {"png", "rawvideo", "ffv1", "huffyuv",
                         "magicyuv"}

TORCH_HINT = ("PyTorch is not installed; the LOTA screen needs the "
              "'lota' extra: pip install -e \".[lota]\"")
WEIGHTS_HINT = ("no LOTA weights on disk; download the upstream release "
                "with scripts/download_lota_weights.py or point "
                f"{ENV_VAR} at the .pth file")


def torch_available() -> bool:
    """True when PyTorch can be imported (no import side effects)."""
    return importlib.util.find_spec("torch") is not None


def image_signal_quality(source: str | Path) -> str:
    """``"full"`` for lossless stills, ``"degraded"`` for lossy ones."""
    if Path(source).suffix.lower() in LOSSY_IMAGE_EXTS:
        return "degraded"
    return "full"


def video_signal_quality(path: str | Path) -> str:
    """``"full"`` only for lossless video codecs; else ``"degraded"``.

    Conservative by design: an unprobed or unknown codec counts as
    degraded, since nearly all video in the wild is lossy.
    """
    from vii.media.ffmpeg import probe

    try:
        probed = probe(path)
    except Exception:
        return "degraded"
    for stream in probed.get("streams", []):
        if stream.get("codec_type") == "video":
            codec = (stream.get("codec_name") or "").lower()
            return "full" if codec in LOSSLESS_VIDEO_CODECS else "degraded"
    return "degraded"


DEGRADED_NOTE = ("Signal degraded: this input passed a lossy step that "
                 "destroys LOTA's low-bit fingerprint, so a REAL vote "
                 "here means 'no signal found', not 'image is real'. "
                 "An AI vote stays informative; anything else is "
                 "inconclusive.")


def _load_net(weights: str | Path | None, device: str | None = None):
    from vii.lota.model import load_net

    resolved = resolve_weights(weights)
    if resolved is None:
        raise FileNotFoundError(WEIGHTS_HINT)
    return load_net(resolved, device=device), resolved


def score_image(source: str | Path, weights: str | Path | None = None,
                device: str | None = None, seed: int = 0) -> dict[str, Any]:
    """Score one image. Returns real/ai probabilities plus the vote."""
    if not torch_available():
        raise RuntimeError(TORCH_HINT)
    import torch

    net, resolved = _load_net(weights, device=device)
    pick = next(net.parameters()).device
    batch = torch.from_numpy(preprocess(source, seed=seed)).unsqueeze(0)
    with torch.no_grad():
        real_prob = float(torch.sigmoid(net(batch.to(pick))).item())
    ai_prob = 1.0 - real_prob
    vote = "ai" if ai_prob > 0.5 else "real"
    quality = image_signal_quality(source)
    if quality == "degraded" and vote == "real":
        verdict: str = "inconclusive"
        note = DEGRADED_NOTE
    else:
        verdict = vote
        note = ("sigmoid(logit) is P(REAL) per upstream test.py; "
                "scores above 0.5 vote REAL, below vote AI.")
    return {"source": str(source), "weights": str(resolved),
            "real_probability": round(real_prob, 4),
            "ai_probability": round(ai_prob, 4),
            "vote": vote, "signal_quality": quality, "verdict": verdict,
            "note": note}


def assess_frames(frames: list[str | Path],
                  weights: str | Path | None = None,
                  device: str | None = None, seed: int = 0,
                  timestamps: list[float | None] | None = None,
                  signal_quality: str = "full"
                  ) -> dict[str, Any]:
    """Score already-sampled frame files; aggregate honestly.

    Returns {status, ai_probability, frames_judged, frames, aggregate,
    weights, signal_quality, verdict, note}. ``timestamps`` optionally
    labels each frame. ``signal_quality`` describes the SOURCE the
    frames came from (``assess_video`` probes the codec); the frame
    files themselves are always lossless PNG. ``verdict`` is the
    guarded conclusion: on degraded signals a REAL-leaning aggregate
    becomes ``"inconclusive"`` instead of ``"real"``.
    """
    if not torch_available():
        return {"status": "unavailable", "ai_probability": None,
                "frames_judged": 0, "frames": [], "aggregate": {},
                "weights": None, "note": TORCH_HINT}
    resolved = resolve_weights(weights)
    if resolved is None:
        return {"status": "unavailable", "ai_probability": None,
                "frames_judged": 0, "frames": [], "aggregate": {},
                "weights": None, "note": WEIGHTS_HINT}
    try:
        net, _ = _load_net(resolved)
    except Exception as e:  # corrupt weights, no CUDA memory, ...
        return {"status": "failed", "ai_probability": None,
                "frames_judged": 0, "frames": [], "aggregate": {},
                "weights": str(resolved),
                "note": f"could not load the classifier: {e}"}
    import torch

    pick = next(net.parameters()).device
    stamps = list(timestamps or []) + [None] * len(frames)
    judged: list[dict] = []
    for index, frame in enumerate(frames):
        name = Path(frame).name
        try:
            batch = torch.from_numpy(
                preprocess(frame, seed=seed + index)).unsqueeze(0)
            with torch.no_grad():
                real_prob = float(
                    torch.sigmoid(net(batch.to(pick))).item())
            ai_prob = 1.0 - real_prob
            judged.append({"frame": name, "ok": True,
                           "timestamp_s": stamps[index],
                           "real_probability": round(real_prob, 4),
                           "ai_probability": round(ai_prob, 4),
                           "signal_quality": signal_quality,
                           "vote": "ai" if ai_prob > 0.5 else "real"})
        except Exception as e:
            judged.append({"frame": name, "ok": False,
                           "timestamp_s": stamps[index],
                           "error": f"{type(e).__name__}: {str(e)[:200]}"})
    good = [j for j in judged if j["ok"]]
    if not good:
        return {"status": "failed", "ai_probability": None,
                "frames_judged": 0, "frames": judged, "aggregate": {},
                "weights": str(resolved),
                "note": "no frame produced a usable score"}
    probs = [g["ai_probability"] for g in good]
    votes_ai = sum(1 for g in good if g["vote"] == "ai")
    aggregate = {"mean_ai": round(statistics.fmean(probs), 4),
                 "median_ai": round(statistics.median(probs), 4),
                 "stdev_ai": round(statistics.pstdev(probs), 4),
                 "min_ai": round(min(probs), 4),
                 "max_ai": round(max(probs), 4),
                 "fraction_ai": round(votes_ai / len(good), 3)}
    status = "success" if len(good) == len(judged) else "partial"
    if signal_quality == "degraded" and aggregate["fraction_ai"] < 0.5:
        verdict = "inconclusive"
        note = DEGRADED_NOTE
    else:
        verdict = "ai" if aggregate["mean_ai"] > 0.5 else "real"
        note = ("Mean AI-probability across judged frames. Upstream "
                "LOTA reports 98.9% accuracy on GenImage still images. "
                "Treat this as screening evidence, never a real/fake "
                "verdict.")
    return {"status": status,
            "ai_probability": aggregate["mean_ai"],
            "frames_judged": len(good), "frames": judged,
            "aggregate": aggregate, "weights": str(resolved),
            "signal_quality": signal_quality, "verdict": verdict,
            "note": note}


def assess_video(path: str | Path, weights: str | Path | None = None,
                 max_frames: int = 8, fps: float = 0.5,
                 device: str | None = None, seed: int = 0
                 ) -> dict[str, Any]:
    """Sample a video uniformly, score each frame, aggregate.

    This sampling-plus-aggregation loop is the VII video extension;
    upstream LOTA only scores single images.
    """
    from vii.media.ffmpeg import sample_frames

    if not torch_available():
        return {"status": "unavailable", "ai_probability": None,
                "frames_judged": 0, "frames": [], "aggregate": {},
                "weights": None, "note": TORCH_HINT}
    if resolve_weights(weights) is None:
        return {"status": "unavailable", "ai_probability": None,
                "frames_judged": 0, "frames": [], "aggregate": {},
                "weights": None, "note": WEIGHTS_HINT}
    quality = video_signal_quality(path)
    with tempfile.TemporaryDirectory(prefix="vii_lota_") as tmpdir:
        # PNG, never JPEG: the bit-plane signal would not survive
        # another lossy encode on top of the video codec.
        frames = sample_frames(path, tmpdir, fps=fps,
                               max_frames=max(1, max_frames), fmt="png")
        stamps = [round(i / fps, 2) if fps > 0 else None
                  for i in range(len(frames))]
        result = assess_frames(frames, weights=weights, device=device,
                               seed=seed, timestamps=stamps,
                               signal_quality=quality)
    result["path"] = str(path)
    result["sampling"] = {"fps": fps, "max_frames": max_frames,
                          "seed": seed}
    return result


def is_image_source(source: str | Path) -> bool:
    """True when the path looks like a still image by extension."""
    return Path(source).suffix.lower() in IMAGE_EXTS


def assess_source(source: str | Path, weights: str | Path | None = None,
                  max_frames: int = 8, fps: float = 0.5,
                  device: str | None = None, seed: int = 0
                  ) -> dict[str, Any]:
    """Score one image or video; images take the single-image path."""
    if is_image_source(source):
        if not torch_available():
            return {"status": "unavailable", "note": TORCH_HINT}
        try:
            scored = score_image(source, weights=weights, device=device,
                                 seed=seed)
        except FileNotFoundError:
            return {"status": "unavailable", "note": WEIGHTS_HINT}
        scored["status"] = "success"
        scored["frames_judged"] = 1
        return scored
    return assess_video(source, weights=weights, max_frames=max_frames,
                        fps=fps, device=device, seed=seed)
