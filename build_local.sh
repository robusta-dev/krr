# Remove old build
rm -rf build
rm -rf dist

# Active venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r .github/build-requirements.txt

# Build. build-on-release.yml says why pkg_resources is excluded.
pyinstaller --exclude-module pkg_resources krr.py
cd dist
zip -r "krr-macos-v1.1.0.zip" krr