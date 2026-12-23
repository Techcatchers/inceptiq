# syntax=docker/dockerfile:1
# One image for the api, the worker and Cloud Run jobs (PRD 06 §4); each overrides the command.
# uv builds the workspace virtualenv; a slim non-root runtime runs it.
# uv's download cache from outside the build, when one is given (`make images UV_SEED=dir`:
# CI passes the cache its python job restores, so a build downloads nothing while uv.lock
# is unchanged); empty otherwise. CI's hosted agents time out connecting to PyPI now and
# then, a different package each time (20 and 27 Nov; the host network and fewer parallel
# downloads didn't help, run 2783).
FROM scratch AS uv-seed

# uv as CI pins it (UV_VERSION), so the seeded cache's format is the one this uv reads.
FROM ghcr.io/astral-sh/uv:0.9.21-python3.14-trixie-slim@sha256:8e600cad355d840b3f396afccef5b1765a64555b2b5130f6361e75378cccd2bc AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
# What is still downloaded waits longer and retries more than uv's 30 s and 3.
ENV UV_HTTP_TIMEOUT=120 UV_HTTP_RETRIES=8
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,from=uv-seed,target=/uv-seed \
    cp -a /uv-seed/. /root/.cache/uv/ && uv sync --frozen --no-dev --all-packages

FROM python:3.14-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76 AS runtime
# The code index (ADR 0005 §7): git (no git-lfs) and CodeGraph's Linux bundle, pinned by
# version and SHA-256 (the release's SHA256SUMS), telemetry off. Only the worker runs them.
ARG CODEGRAPH_VERSION=1.2.0
# CodeGraph 1.2.0 bundles picomatch 4.0.3, which has CVE-2026-33671; 4.0.4 fixes it. pip goes too:
# nothing here uses it, and it brings an old setuptools.
ARG PICOMATCH_VERSION=4.0.4
ARG PICOMATCH_SHA256=515b5ab666558ed9a117483a310892aede54a68dd78f2d8db6604513e578571c
ARG TARGETARCH
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends git ca-certificates curl; \
    case "${TARGETARCH:-amd64}" in \
      amd64) arch=x64; sum=a6db0d1d13fe8be96caae70bd326ef5497a3b4d3e78636ff8250046945c33b2d ;; \
      arm64) arch=arm64; sum=30ca3eeef61aecd92f58059f635460a674945e6e382c9c3f70d5a9ef1893185e ;; \
      *) echo "no CodeGraph bundle for ${TARGETARCH}"; exit 1 ;; \
    esac; \
    curl -fsSLo /tmp/codegraph.tar.gz "https://github.com/colbymchenry/codegraph/releases/download/v${CODEGRAPH_VERSION}/codegraph-linux-${arch}.tar.gz"; \
    echo "${sum}  /tmp/codegraph.tar.gz" | sha256sum -c -; \
    mkdir -p /opt/codegraph; \
    tar -xzf /tmp/codegraph.tar.gz -C /opt/codegraph --strip-components=1; \
    ln -s /opt/codegraph/bin/codegraph /usr/local/bin/codegraph; \
    curl -fsSLo /tmp/picomatch.tgz "https://registry.npmjs.org/picomatch/-/picomatch-${PICOMATCH_VERSION}.tgz"; \
    echo "${PICOMATCH_SHA256}  /tmp/picomatch.tgz" | sha256sum -c -; \
    tar -xzf /tmp/picomatch.tgz -C /opt/codegraph/lib/node_modules/picomatch --strip-components=1; \
    rm /tmp/codegraph.tar.gz /tmp/picomatch.tgz; \
    python -m pip uninstall -y --root-user-action=ignore pip; \
    apt-get purge -y curl; apt-get autoremove -y; rm -rf /var/lib/apt/lists/*
ENV DO_NOT_TRACK=1 CODEGRAPH_TELEMETRY=0
RUN useradd --create-home --uid 10001 app
# The worker's cache of the code index (IQ_INDEX_CACHE_DIR, ADR 0018): a fresh named
# volume copies this owner. A sync clones into /tmp and removes it (phase 2).
RUN mkdir -p /index-cache && chown app /index-cache
WORKDIR /app
COPY --from=build --chown=app:app /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# No access log: it prints raw query strings, and OAuth callbacks carry a code. The app
# logs `http.response` with the route template instead (PRD 16 §5).
CMD ["uvicorn", "core.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
