# VII application image: API server plus CLI/TUI plus offline LOTA screen.
#
# Build from the repository root:
#   docker build -t vii .
#
# One-shot screens (mount media read-only, keep weights + state in ./data):
#   docker run --rm -v $PWD/data:/app/data -v $PWD/clips:/clips:ro vii \
#     lota /clips/shot.mp4
#   docker run --rm -v $PWD/data:/app/data -v $PWD/clips:/clips:ro vii \
#     check /clips/shot.mp4 --quick
#
# API server (keys required: the server refuses unauthenticated
# non-loopback binds, and 0.0.0.0 inside a container is non-loopback):
#   docker run -d --name vii-api -p 8765:8765 \
#     -e VII_API_HOST=0.0.0.0 -e VII_REQUIRE_AUTH=true \
#     -e VII_API_KEYS='<service-key>' -e MODEL_API_KEY='<meta-key>' \
#     -v $PWD/data:/app/data --entrypoint vii-api vii
#
# LOTA weights (~94 MB) are NOT baked into the image. Download once on
# the host (python scripts/download_lota_weights.py, or manually from
# the links in docs/LOTA.md) into ./data/weights/ and mount ./data.
# The image is online-installed: torch CPU wheels and the app extras
# come from PyPI, since the offline wheelhouse/ has no torch build.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ src/
COPY scripts/download_lota_weights.py scripts/download_lota_weights.py

# App stack from PyPI, then torch CPU-only (the default torch index
# pulls multi-GB CUDA builds; the LOTA screen runs fine on CPU).
RUN pip install --no-cache-dir ".[app,mcp]" \
    && pip install --no-cache-dir \
      --extra-index-url https://download.pytorch.org/whl/cpu ".[lota]"

VOLUME /app/data
# NOTE: no VII_API_HOST here on purpose. Baking 0.0.0.0 into the image
# would trip the "refusing to run unauthenticated" guard for every
# one-shot CLI command too. The compose api service sets the host plus
# VII_REQUIRE_AUTH/VII_API_KEYS, which is the only place serving HTTP.
ENV VII_STORAGE_DIR=/app/data

EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${VII_API_PORT:-8765}/v1/health || exit 1

ENTRYPOINT ["vii"]
CMD ["--help"]
