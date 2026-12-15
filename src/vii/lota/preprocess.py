"""Bit-plane patch extraction for LOTA screening.

Adapted from ``bit_patch.py`` in
https://github.com/hongsong-wang/LOTA (MIT, Copyright (c) 2025
hongsongwang; upstream commit 7e2a508). The algorithm is unchanged:

1. Keep the low 3 bits of every R, G, B channel and scale 0..7 to
   0..255 (the "scaling" bit mode).
2. Draw 64 random 32x32 crops from that noise image.
3. Keep the crop with the largest gradient energy (sum of absolute
   horizontal, vertical, and diagonal neighbor differences).
4. Resize the winning patch to 256x256 for the classifier.

VII changes versus upstream: deterministic sampling through an
explicit ``seed`` (upstream crops are unseeded), NumPy + Pillow only
(upstream uses OpenCV and torchvision), and typed, documented helpers.
ImageNet normalization matches upstream ``loader.py``
(mean [0.485, 0.456, 0.406], std [0.229, 0.224, 0.225]).
"""
from __future__ import annotations

import random
from pathlib import Path

import numpy as np
from PIL import Image

IMG_HEIGHT = 256
PATCH_SIZE = 32
NUM_PATCHES = (IMG_HEIGHT // PATCH_SIZE) ** 2  # 64, as upstream
NORM_MEAN = (0.485, 0.456, 0.406)
NORM_STD = (0.229, 0.224, 0.225)


def low_bit_noise(rgb: np.ndarray) -> np.ndarray:
    """Low-3-bit noise image: (channel & 0x07) scaled to 0..255."""
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError(f"expected an (H, W, 3) image, got {rgb.shape}")
    low3 = np.asarray(rgb, dtype=np.uint8) & 0x07
    return (low3 * (255 // 7)).astype(np.uint8)


def gradient_energy(patch: np.ndarray) -> int:
    """Four-direction neighbor-difference energy of one patch."""
    grid = np.asarray(patch).astype(np.int64)
    horizontal = np.abs(grid[:, :-1, :] - grid[:, 1:, :]).sum()
    vertical = np.abs(grid[:-1, :, :] - grid[1:, :, :]).sum()
    diagonal = np.abs(grid[:-1, :-1, :] - grid[1:, 1:, :]).sum()
    diagonal += np.abs(grid[1:, :-1, :] - grid[:-1, 1:, :]).sum()
    return int(horizontal + vertical + diagonal)


def select_patch(noise: Image.Image, patch_size: int = PATCH_SIZE,
                 num_patches: int = NUM_PATCHES,
                 seed: int = 0) -> Image.Image:
    """Draw ``num_patches`` seeded crops; return the max-energy one."""
    rng = random.Random(seed)
    w, h = noise.size
    if min(w, h) < patch_size:
        noise = noise.resize((IMG_HEIGHT, IMG_HEIGHT), Image.BILINEAR)
        w, h = noise.size
    best: Image.Image | None = None
    best_energy = -1
    for _ in range(max(1, num_patches)):
        left = rng.randint(0, w - patch_size)
        top = rng.randint(0, h - patch_size)
        crop = noise.crop((left, top, left + patch_size, top + patch_size))
        energy = gradient_energy(np.asarray(crop))
        if energy > best_energy:
            best_energy = energy
            best = crop
    assert best is not None  # num_patches >= 1 always yields a crop
    return best


def bit_patch(patch_source: Image.Image | np.ndarray,
              img_height: int = IMG_HEIGHT,
              patch_size: int = PATCH_SIZE,
              seed: int = 0) -> np.ndarray:
    """Full upstream pipeline: noise image, best patch, resized array."""
    if isinstance(patch_source, np.ndarray):
        rgb = patch_source
    else:
        rgb = np.asarray(patch_source.convert("RGB"))
    noise = Image.fromarray(low_bit_noise(rgb))
    best = select_patch(noise, patch_size=patch_size, seed=seed)
    return np.asarray(best.resize((img_height, img_height), Image.BILINEAR))


def to_model_input(patch: np.ndarray) -> np.ndarray:
    """Scale to 0..1, normalize with upstream ImageNet stats, CHW float32."""
    arr = np.asarray(patch, dtype=np.float32) / 255.0
    mean = np.array(NORM_MEAN, dtype=np.float32).reshape(1, 1, 3)
    std = np.array(NORM_STD, dtype=np.float32).reshape(1, 1, 3)
    return ((arr - mean) / std).transpose(2, 0, 1).astype(np.float32)


def preprocess(source: str | Path | Image.Image | np.ndarray,
               seed: int = 0) -> np.ndarray:
    """One image file, Pillow image, or array to classifier-ready CHW."""
    if isinstance(source, (str, Path)):
        with Image.open(source) as img:
            img.load()
            patch = bit_patch(img, seed=seed)
    else:
        patch = bit_patch(source, seed=seed)
    return to_model_input(patch)
