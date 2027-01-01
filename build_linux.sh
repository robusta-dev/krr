# Remove old build
rm -rf build
rm -rf dist

uv sync --locked --no-dev --group build --no-install-project
apt-get install binutils

# Build
uv run --no-sync pyinstaller krr.py
