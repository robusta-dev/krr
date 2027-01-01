# The tag is the floor of required-version in enforcer/pyproject.toml and the digest is that tag's: change
# all three together
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.12-alpine AS app
ENV LANG=C.UTF-8
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/app/venv/bin:$PATH"

# Pull in all pending Alpine security updates (openssl/libssl3/libcrypto3,
# sqlite-libs for CVE-2025-6965, etc.). The base image is only rebuilt
# periodically, so without this the image ships whatever the base was built with.
RUN apk update && apk upgrade --no-cache \
    && apk add --no-cache --upgrade sqlite-libs sqlite libssl3 libcrypto3

# Set the working directory
WORKDIR /app/enforcer

# Install the dependencies in uv.lock into /app/venv. Then drop the system pip, which vendors
# setuptools 70.3.0 (CVE-2025-47273), and the copy that ensurepip bundles: the enforcer never
# calls pip at runtime.
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    UV_PROJECT_ENVIRONMENT=/app/venv UV_PYTHON_DOWNLOADS=never \
    uv sync --locked --no-dev --compile-bytecode --no-cache \
    && rm -f /usr/local/lib/python3.*/ensurepip/_bundled/pip-*.whl \
    && /usr/local/bin/python -m pip uninstall -y pip

COPY ./*.py .
COPY ./dal/ dal/
COPY ./resources/ resources/

CMD ["python", "enforcer_main.py"]

# The image with the dev group, for CI's tests: docker build --target test
FROM app AS test
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    UV_PROJECT_ENVIRONMENT=/app/venv UV_PYTHON_DOWNLOADS=never uv sync --locked

# The last stage is what a build without --target makes
FROM app
