"""LOTA bit-plane screening: preprocessing, weights, aggregation, CLI."""
from __future__ import annotations

import sys

import pytest

numpy = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image", reason="Pillow is required")


# -- preprocessing ---------------------------------------------------------

def test_low_bit_noise_scales_low3_bits():
    from vii.lota.preprocess import low_bit_noise

    rgb = numpy.zeros((4, 5, 3), dtype=numpy.uint8)
    rgb[0, 0] = [7, 3, 0]      # low bits kept verbatim
    rgb[0, 1] = [255, 8, 16]   # 255 -> 7, 8 -> 0, 16 -> 0
    out = low_bit_noise(rgb)
    assert out.dtype == numpy.uint8
    # Upstream scales by (255 // 7) == 36, so the top value is 7 * 36.
    assert out[0, 0].tolist() == [7 * 36, 3 * 36, 0]
    assert out[0, 1].tolist() == [7 * 36, 0, 0]


def test_low_bit_noise_rejects_non_rgb():
    from vii.lota.preprocess import low_bit_noise

    with pytest.raises(ValueError):
        low_bit_noise(numpy.zeros((8, 8), dtype=numpy.uint8))


def test_gradient_energy_flat_is_zero_and_step_is_positive():
    from vii.lota.preprocess import gradient_energy

    flat = numpy.full((8, 8, 3), 128, dtype=numpy.uint8)
    assert gradient_energy(flat) == 0
    step = flat.copy()
    step[:, 4:, :] = 0
    assert gradient_energy(step) > 0


def test_bit_patch_shape_range_and_determinism():
    from vii.lota.preprocess import bit_patch

    rng = numpy.random.default_rng(7)
    img = Image.fromarray(rng.integers(0, 256, (300, 400, 3),
                                       dtype=numpy.uint8))
    first = bit_patch(img, seed=3)
    second = bit_patch(img, seed=3)
    assert first.shape == (256, 256, 3)
    assert first.dtype == numpy.uint8
    assert numpy.array_equal(first, second)


def test_to_model_input_shape_and_dtype():
    from vii.lota.preprocess import to_model_input

    patch = numpy.full((256, 256, 3), 128, dtype=numpy.uint8)
    out = to_model_input(patch)
    assert out.shape == (3, 256, 256)
    assert out.dtype == numpy.float32


def test_preprocess_accepts_file_and_array(tmp_path):
    from vii.lota.preprocess import preprocess

    arr = numpy.full((100, 120, 3), 200, dtype=numpy.uint8)
    img = Image.fromarray(arr)
    saved = tmp_path / "shot.png"
    img.save(saved)
    from_file = preprocess(saved, seed=1)
    from_array = preprocess(arr, seed=1)
    assert from_file.shape == (3, 256, 256)
    assert numpy.allclose(from_file, from_array, atol=1e-5)


# -- weights ---------------------------------------------------------------

def test_resolve_weights_prefers_explicit_over_env(tmp_path, monkeypatch):
    from vii.lota.weights import resolve_weights

    explicit = tmp_path / "a.pth"
    env_file = tmp_path / "b.pth"
    explicit.write_bytes(b"a")
    env_file.write_bytes(b"b")
    monkeypatch.setenv("VII_LOTA_WEIGHTS", str(env_file))
    assert resolve_weights(explicit) == explicit
    assert resolve_weights() == env_file


def test_resolve_weights_none_when_nothing_on_disk(tmp_path, monkeypatch):
    from vii.lota.weights import resolve_weights

    monkeypatch.setenv("VII_LOTA_WEIGHTS", str(tmp_path / "missing.pth"))
    monkeypatch.chdir(tmp_path)
    assert resolve_weights() is None


def test_download_weights_rejects_unknown_release(tmp_path):
    from vii.lota.weights import download_weights

    with pytest.raises(ValueError):
        download_weights(tmp_path / "x.pth", release="nope")


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body
        self._read = False
        self.headers = {}

    def read(self, n: int = -1) -> bytes:
        if self._read:
            return b""
        self._read = True
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeOpener:
    def __init__(self, bodies: list[bytes]):
        self._bodies = list(bodies)

    def open(self, _url, timeout=None):
        return _FakeResponse(self._bodies.pop(0))


def _patch_opener(monkeypatch, bodies: list[bytes]):
    import urllib.request

    monkeypatch.setattr(urllib.request, "build_opener",
                        lambda *a: _FakeOpener(bodies))


def test_download_weights_refuses_html_signin_page(tmp_path, monkeypatch):
    _patch_opener(monkeypatch, [b"<!doctype html><html>sign in</html>"])
    from vii.lota.weights import download_weights

    dest = tmp_path / "w.pth"
    with pytest.raises(RuntimeError, match="manually"):
        download_weights(dest)
    assert not dest.exists()


def test_download_weights_refuses_small_payload(tmp_path, monkeypatch):
    _patch_opener(monkeypatch, [b"\x89PNG-tiny"])
    from vii.lota.weights import download_weights

    with pytest.raises(RuntimeError, match="manually"):
        download_weights(tmp_path / "w.pth")


def test_download_weights_confirm_flow_writes_file(tmp_path, monkeypatch):
    import vii.lota.weights as weights

    monkeypatch.setattr(weights, "MIN_WEIGHT_BYTES", 4)
    _patch_opener(monkeypatch, [b"page confirm=tok123 here",
                                b"BIGPAYLOAD"])
    out = weights.download_weights(tmp_path / "w.pth")
    assert out.read_bytes() == b"BIGPAYLOAD"


def test_download_weights_removes_html_second_response(tmp_path,
                                                       monkeypatch):
    import vii.lota.weights as weights

    monkeypatch.setattr(weights, "MIN_WEIGHT_BYTES", 4)
    _patch_opener(monkeypatch, [b"page confirm=tok123 here",
                                b"<!doctype html>"])
    dest = tmp_path / "w.pth"
    with pytest.raises(RuntimeError, match="manually"):
        weights.download_weights(dest)
    assert not dest.exists()


# -- detection without torch ------------------------------------------------

class _NoTorch:
    def __init__(self, monkeypatch):
        monkeypatch.setattr("vii.lota.detect.torch_available",
                            lambda: False)


def test_score_image_without_torch_raises(tmp_path, monkeypatch):
    _NoTorch(monkeypatch)
    from vii.lota.detect import score_image

    img = tmp_path / "s.png"
    Image.fromarray(numpy.zeros((32, 32, 3), dtype=numpy.uint8)).save(img)
    with pytest.raises(RuntimeError, match="PyTorch"):
        score_image(img)


def test_assess_frames_without_torch_is_unavailable(monkeypatch):
    _NoTorch(monkeypatch)
    from vii.lota.detect import assess_frames

    out = assess_frames(["whatever.jpg"])
    assert out["status"] == "unavailable"
    assert out["ai_probability"] is None


def test_assess_video_without_torch_is_unavailable(monkeypatch):
    _NoTorch(monkeypatch)
    from vii.lota.detect import assess_video

    out = assess_video("whatever.mp4")
    assert out["status"] == "unavailable"


def test_assess_source_image_without_torch_is_unavailable(tmp_path,
                                                          monkeypatch):
    _NoTorch(monkeypatch)
    from vii.lota.detect import assess_source

    img = tmp_path / "s.png"
    Image.fromarray(numpy.zeros((32, 32, 3), dtype=numpy.uint8)).save(img)
    out = assess_source(img)
    assert out["status"] == "unavailable"


# -- aggregation with a stubbed classifier ----------------------------------

class _FakeTensor:
    def __init__(self, value=0.0):
        self._value = value

    def unsqueeze(self, _dim):
        return self

    def to(self, _device):
        return self

    def item(self):
        return self._value


class _FakeNoGrad:
    def __enter__(self):
        return None

    def __exit__(self, *exc):
        return False


class _FakeTorch:
    """Minimal torch surface used by assess_frames (sigmoid-space)."""

    def __init__(self, real_probs):
        self._probs = list(real_probs)
        self._calls = 0

    def from_numpy(self, _arr):
        return _FakeTensor()

    def sigmoid(self, _tensor):
        value = self._probs[self._calls % len(self._probs)]
        self._calls += 1
        return _FakeTensor(value)

    def no_grad(self):
        return _FakeNoGrad()


class _FakeParam:
    device = "cpu"


class _FakeNet:
    def parameters(self):
        return iter([_FakeParam()])

    def __call__(self, batch):
        return batch


def _stub_classifier(monkeypatch, real_probs, tmp_path):
    import vii.lota.detect as detect

    weights = tmp_path / "fake.pth"
    weights.write_bytes(b"fake")
    monkeypatch.setattr(detect, "torch_available", lambda: True)
    monkeypatch.setattr(detect, "resolve_weights", lambda w=None: weights)
    monkeypatch.setattr(detect, "_load_net",
                        lambda w, device=None: (_FakeNet(), weights))
    monkeypatch.setitem(sys.modules, "torch", _FakeTorch(real_probs))


def _write_frame(path, shade):
    Image.fromarray(numpy.full((64, 64, 3), shade,
                               dtype=numpy.uint8)).save(path)


def test_assess_frames_aggregates_stubbed_scores(tmp_path, monkeypatch):
    _stub_classifier(monkeypatch, [0.9, 0.2, 0.8], tmp_path)
    from vii.lota.detect import assess_frames

    frames = []
    for i, shade in enumerate((10, 20, 30)):
        fp = tmp_path / f"frame_{i:03d}.jpg"
        _write_frame(fp, shade)
        frames.append(fp)
    out = assess_frames([str(f) for f in frames],
                        timestamps=[0.0, 2.0, 4.0])
    assert out["status"] == "success"
    # ai probs are 1 - real: [0.1, 0.8, 0.2]
    assert out["ai_probability"] == pytest.approx(0.3667, abs=1e-4)
    assert out["frames_judged"] == 3
    assert out["aggregate"]["fraction_ai"] == pytest.approx(1 / 3, abs=1e-3)
    assert out["aggregate"]["median_ai"] == pytest.approx(0.2)
    assert [f["vote"] for f in out["frames"]] == ["real", "ai", "real"]
    assert out["frames"][1]["timestamp_s"] == 2.0


def test_assess_frames_partial_when_one_frame_fails(tmp_path, monkeypatch):
    _stub_classifier(monkeypatch, [0.1], tmp_path)
    from vii.lota.detect import assess_frames

    good = tmp_path / "frame_000.jpg"
    _write_frame(good, 10)
    out = assess_frames([str(good), str(tmp_path / "missing.jpg")])
    assert out["status"] == "partial"
    assert out["frames_judged"] == 1
    assert out["frames"][1]["ok"] is False


def test_assess_frames_failed_when_no_frame_scores(tmp_path, monkeypatch):
    _stub_classifier(monkeypatch, [0.1], tmp_path)
    from vii.lota.detect import assess_frames

    out = assess_frames([str(tmp_path / "missing.jpg")])
    assert out["status"] == "failed"
    assert out["ai_probability"] is None


# -- signal-quality guard ----------------------------------------------------

def test_image_signal_quality_by_extension():
    from vii.lota.detect import image_signal_quality

    assert image_signal_quality("a.png") == "full"
    assert image_signal_quality("a.bmp") == "full"
    assert image_signal_quality("a.jpg") == "degraded"
    assert image_signal_quality("a.JPEG") == "degraded"
    assert image_signal_quality("a.webp") == "degraded"
    assert image_signal_quality("a.gif") == "degraded"


def test_video_signal_quality_by_codec(monkeypatch):
    import vii.media.ffmpeg as ffmpeg
    from vii.lota.detect import video_signal_quality

    def fake_probe(codec):
        def _probe(_path):
            return {"streams": [{"codec_type": "video",
                                 "codec_name": codec}]}
        return _probe

    monkeypatch.setattr(ffmpeg, "probe", fake_probe("h264"))
    assert video_signal_quality("x.mp4") == "degraded"
    monkeypatch.setattr(ffmpeg, "probe", fake_probe("png"))
    assert video_signal_quality("x.mkv") == "full"
    monkeypatch.setattr(ffmpeg, "probe", fake_probe("ffv1"))
    assert video_signal_quality("x.mkv") == "full"

    def _boom(_path):
        raise ffmpeg.FFmpegError("nope")

    monkeypatch.setattr(ffmpeg, "probe", _boom)
    assert video_signal_quality("x.mp4") == "degraded"


def test_assess_frames_degraded_real_votes_are_inconclusive(tmp_path,
                                                            monkeypatch):
    _stub_classifier(monkeypatch, [0.9, 0.95], tmp_path)
    from vii.lota.detect import assess_frames

    frames = []
    for i in range(2):
        fp = tmp_path / f"frame_{i:03d}.jpg"
        _write_frame(fp, 10 + i)
        frames.append(str(fp))
    out = assess_frames(frames, signal_quality="degraded")
    assert [f["vote"] for f in out["frames"]] == ["real", "real"]
    assert out["verdict"] == "inconclusive"
    assert out["signal_quality"] == "degraded"
    assert "inconclusive" in out["note"]


def test_assess_frames_degraded_ai_majority_stays_ai(tmp_path,
                                                     monkeypatch):
    _stub_classifier(monkeypatch, [0.1, 0.2, 0.9], tmp_path)
    from vii.lota.detect import assess_frames

    frames = []
    for i in range(3):
        fp = tmp_path / f"frame_{i:03d}.jpg"
        _write_frame(fp, 10 + i)
        frames.append(str(fp))
    out = assess_frames(frames, signal_quality="degraded")
    assert out["verdict"] == "ai"


def test_assess_frames_full_signal_verdict_matches_votes(tmp_path,
                                                         monkeypatch):
    _stub_classifier(monkeypatch, [0.9, 0.95], tmp_path)
    from vii.lota.detect import assess_frames

    frames = []
    for i in range(2):
        fp = tmp_path / f"frame_{i:03d}.png"
        _write_frame(fp, 10 + i)
        frames.append(str(fp))
    out = assess_frames(frames, signal_quality="full")
    assert out["verdict"] == "real"
    assert out["signal_quality"] == "full"


def test_cli_lota_degraded_jpg_reports_inconclusive(tmp_path, monkeypatch,
                                                    capsys):
    import json

    _stub_classifier(monkeypatch, [0.99], tmp_path)
    from vii.cli import main

    img = tmp_path / "s.jpg"
    _write_frame(img, 10)
    assert main(["lota", str(img), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["vote"] == "real"
    assert payload["signal_quality"] == "degraded"
    assert payload["verdict"] == "inconclusive"


# -- CLI --------------------------------------------------------------------

def test_cli_lota_missing_file_exit_2(capsys):
    from vii.cli import main

    assert main(["lota", "no-such-file.mp4"]) == 2


def test_cli_lota_json_unavailable_without_torch(tmp_path, monkeypatch,
                                                 capsys):
    import json

    _NoTorch(monkeypatch)
    from vii.cli import main

    img = tmp_path / "s.png"
    Image.fromarray(numpy.zeros((32, 32, 3), dtype=numpy.uint8)).save(img)
    assert main(["lota", str(img), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "unavailable"


def test_cli_lota_text_unavailable_exit_3(tmp_path, monkeypatch, capsys):
    _NoTorch(monkeypatch)
    from vii.cli import main

    img = tmp_path / "s.png"
    Image.fromarray(numpy.zeros((32, 32, 3), dtype=numpy.uint8)).save(img)
    assert main(["lota", str(img)]) == 3


# -- quick_look wiring -------------------------------------------------------

def test_quick_look_lota_unavailable_without_torch(tmp_path, monkeypatch):
    _NoTorch(monkeypatch)
    from vii import VII
    from vii.config import Settings

    s = Settings(_env_file=None, VII_DEMO_MODE=True,
                 VII_DATABASE_URL=f"sqlite:///{tmp_path}/vii.db",
                 VII_STORAGE_DIR=tmp_path)
    out = VII(settings=s)._assess_lota(tmp_path / "x.mp4", ["f.jpg"],
                                       str(tmp_path))
    assert out["status"] == "unavailable"
    assert out["ai_probability"] is None
    # Must reach the torch check, not the ImportError fallback: a wrong
    # import inside _assess_lota would also return unavailable and hide.
    assert "missing dependency" not in out["note"]


def test_quick_look_includes_lota_section(tmp_path):
    import shutil
    import subprocess

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    from vii import VII
    from vii.config import Settings

    src = tmp_path / "tiny.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=black:size=64x64:duration=1",
                    str(src)], check=True, timeout=60)
    s = Settings(_env_file=None, VII_DEMO_MODE=True,
                 VII_DATABASE_URL=f"sqlite:///{tmp_path}/vii.db",
                 VII_STORAGE_DIR=tmp_path)
    out = VII(settings=s).quick_look(src)
    assert "lota" in out
    assert out["lota"]["status"] in ("success", "partial", "unavailable",
                                     "failed")


def test_sample_frames_png_format(tmp_path):
    import shutil
    import subprocess

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    from vii.media.ffmpeg import sample_frames

    src = tmp_path / "tiny.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=black:size=64x64:duration=2",
                    str(src)], check=True, timeout=60)
    frames = sample_frames(src, tmp_path / "png", fps=1, max_frames=2,
                           fmt="png")
    assert len(frames) == 2
    assert all(f.suffix == ".png" for f in frames)


def test_sample_frames_rejects_unknown_format(tmp_path):
    from vii.media.ffmpeg import FFmpegError, sample_frames

    with pytest.raises(FFmpegError):
        sample_frames(tmp_path / "x.mp4", tmp_path, fmt="gif")


# -- model (torch only) ------------------------------------------------------

def test_lota_net_output_shape_single_logit():
    torch = pytest.importorskip("torch")
    from vii.lota.model import LotaNet

    net = LotaNet().eval()
    with torch.no_grad():
        out = net(torch.zeros(1, 3, 256, 256))
    assert tuple(out.shape) == (1, 1)


def test_load_net_missing_file_raises(tmp_path):
    pytest.importorskip("torch")
    from vii.lota.model import load_net

    with pytest.raises(FileNotFoundError):
        load_net(tmp_path / "missing.pth")
