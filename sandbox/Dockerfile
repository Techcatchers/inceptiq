# syntax=docker/dockerfile:1
# The sandbox (ADR 0012 §2): runs PROTOLAB's model-written code, one subprocess per run.
# Standard library only. Compose runs it read-only, unprivileged and with no way out.
FROM python:3.14-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
# No pip: nothing here installs anything, and it brings an old setuptools.
RUN useradd --no-create-home --uid 10001 sandbox && mkdir /app \
    && python -m pip uninstall -y --root-user-action=ignore pip
# Root-owned and read-only: the code it runs can't change the server or the child.
COPY --chmod=0444 server.py child.py /app/
USER 10001
EXPOSE 8080
CMD ["python", "-I", "-S", "/app/server.py"]
