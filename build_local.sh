# Remove old build
rm -rf build
rm -rf dist

uv sync --locked --no-dev --group build --no-install-project

# Build
uv run --no-sync pyinstaller krr.py
cd dist
zip -r "krr-macos-v1.1.0.zip" krr