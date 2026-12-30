# Use the official Python 3.12 slim image as the base image
FROM python:3.12-slim AS builder
ENV LANG=C.UTF-8
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/app/venv/bin:$PATH"

# Pull in all pending Debian security updates (e.g. openssl/libssl3t64
# 3.5.7-1~deb13u2, which fixes the CVEs reported against 3.5.6-1~deb13u2).
# The base image is only rebuilt periodically, so without this step the image
# ships whatever package versions the base happened to be built with.
RUN apt-get update && \
    apt-get dist-upgrade -y --no-install-recommends && \
    dpkg --add-architecture arm64 && \
    dpkg --compare-versions "$(dpkg-query -W -f='${Version}' libssl3t64)" ge 3.5.7-1~deb13u2

# Set the working directory
WORKDIR /app

# Install the packages of uv.lock. The export, unlike uv sync, does not hold the image's Python to
# requires-python. grapheme has no wheel: it is built with the setuptools version in uv.lock.
# Then drop pip and the copy that ensurepip bundles: krr never calls pip at runtime.
RUN --mount=from=ghcr.io/astral-sh/uv:0.14.0,source=/uv,target=/usr/local/bin/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv export --locked --no-dev --no-emit-project --output-file /tmp/requirements.txt --quiet \
    && uv pip install --system --no-cache --compile-bytecode --require-hashes --no-deps \
      --build-constraints /tmp/requirements.txt -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt \
    && rm -f /usr/local/lib/python3.12/ensurepip/_bundled/pip-*.whl \
    && pip uninstall -y pip

# Copy the rest of the application code
COPY ./krr.py krr.py
COPY ./robusta_krr/ robusta_krr/
COPY ./intro.txt intro.txt

# Remove unused OS packages with unfixed CVEs (perl-base: 4 CRITICAL; util-linux
# family: HIGH). Also remove libattr1/libacl1 (CVE-2026-54371, CVE-2026-54369,
# CVE-2026-54370): trixie has no fixed version, so scanners flag *any* installed
# version, even the fixed sid build. The vulnerable code lives in the
# getfattr/setfattr/setfacl binaries, which were never installed; only the shared
# libraries were, pulled in by coreutils/tar/sed/passwd, so those go too. This
# leaves the runtime image without ls/cat/cp/tar/sed (python and bash remain).
# dpkg exits non-zero on essential-package warnings even on success, so removals
# and runtime sanity are verified explicitly instead.
RUN rm -rf /var/lib/apt/lists/* \
    ; dpkg --purge --force-remove-essential --force-depends passwd \
    ; dpkg --purge --force-remove-essential --force-depends \
      perl-base \
      util-linux bsdutils mount \
      libmount1 libblkid1 libsmartcols1 liblastlog2-2 libuuid1 \
      tar sed coreutils libacl1 libattr1 \
    ; dpkg --clear-avail \
    ; for p in perl-base util-linux bsdutils mount libmount1 libblkid1 \
                libsmartcols1 liblastlog2-2 libuuid1 \
                passwd tar sed coreutils libacl1 libattr1; do \
         status="$(dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null || true)"; \
         if [ -n "$status" ] && [ "$status" != "not-installed" ]; then \
           echo "ERROR: $p was not removed (status: $status)" >&2; exit 1; \
         fi; \
       done \
    && python -c "import robusta_krr" \
    && python -c "import uuid; uuid.uuid4(); uuid.uuid1(); uuid.getnode()" \
    && bash -c 'echo bash-ok' \
    && echo "purge verified"

# Run 'krr simple'
CMD ["python", "krr.py", "simple"]
