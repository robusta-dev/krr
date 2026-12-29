# Remove old build
rm -rf build
rm -rf dist

# MacOS Build first

# Active venv
# python -m pip install -r requirements.txt
pip install -r .github/build-requirements.txt
apt-get install binutils

# source .venv/bin/activate

# Build. build-on-release.yml says why pkg_resources is excluded.
pyinstaller --exclude-module pkg_resources krr.py
cd dist
# zip -r "krr-linux-v1.1.0.zip" krr

# Deactivate venv
# deactivate