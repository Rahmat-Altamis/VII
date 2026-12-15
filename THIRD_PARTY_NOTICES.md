# Third-party notices

This file records third-party code adapted into VII, with its source,
authors, and license. Short attribution also lives in the adapted
modules' docstrings; this file keeps the full license text.

## LOTA: Bit-Planes Guided AI-Generated Image Detection

- Source: <https://github.com/hongsong-wang/LOTA>
- Upstream commit at integration time:
  `7e2a508201e773aef1a9627a0dda04dc8532c5ad`
- Authors: Hongsong Wang, Renxi Cheng, Yang Zhang, Chaolei Han, Jie Gui
  (Southeast University, Nanjing, China)
- Paper: Proceedings of the IEEE/CVF International Conference on
  Computer Vision (ICCV), October 2025, pages 17246-17255.
  <https://openaccess.thecvf.com/content/ICCV2025/html/Wang_LOTA_Bit-Planes_Guided_AI-Generated_Image_Detection_ICCV_2025_paper.html>
  (arXiv: <https://arxiv.org/abs/2510.14230>)
- Pretrained weights: the authors' Google Drive releases linked from
  the upstream README ("Evaluation" section); fetched on demand by
  `scripts/download_lota_weights.py`, never bundled with VII.
- Adapted files: upstream `bit_patch.py` and `model.py` became
  `src/vii/lota/preprocess.py` and `src/vii/lota/model.py`.
- What changed versus upstream: deterministic seeded patch sampling
  (upstream crops are unseeded), NumPy + Pillow preprocessing instead
  of OpenCV + torchvision, typed APIs, and a new video extension
  (frame sampling plus temporal aggregation in
  `src/vii/lota/detect.py`). The detection algorithm itself
  (low-3-bit scaling, maximum-gradient 32x32 patch, ResNet-50
  single-logit classifier) and the score semantics
  (`sigmoid(logit)` = P(REAL)) are unchanged. See `docs/LOTA.md`.
- License: MIT, Copyright (c) 2025 hongsongwang. Full text:

```text
MIT License

Copyright (c) 2025 hongsongwang

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
