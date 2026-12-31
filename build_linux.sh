# Remove old build
rm -rf build
rm -rf dist

# MacOS Build first

uv sync --locked --no-dev --group build --no-install-project
apt-get install binutils

# Build
uv run --no-sync pyinstaller krr.py
cd dist
# zip -r "krr-linux-v1.1.0.zip" krr