#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || { echo "Build on Linux x86-64." >&2; exit 1; }

export UV_MANAGED_PYTHON=1
uv sync --inexact --locked --python 3.12 --group release --no-install-project
python="${UV_PROJECT_ENVIRONMENT:-.venv}/bin/python"
"$python" -B -m unittest discover -s tests
"$python" -m PyInstaller --noconfirm --clean scripts/papirus-folder-extras.spec
"$python" scripts/check-binary.py dist/papirus-folder-extras
uv build --python 3.12

version=$("$python" -c 'from papirus_folder_extras import __version__; print(__version__)')
name="papirus-folder-extras-$version-linux-x86_64"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/$name"
cp dist/papirus-folder-extras LICENSE NOTICE.md README.md "$stage/$name/"
mkdir -p "$stage/$name/docs/images" "$stage/$name/licenses"
cp docs/{GLOSSARY,building,usage}.md "$stage/$name/docs/"
cp docs/images/*.{png,svg} "$stage/$name/docs/images/"
cp licenses/*.txt "$stage/$name/licenses/"
"$python" - "$stage/$name/licenses" <<'PY'
from importlib.metadata import distribution
from pathlib import Path
from shutil import copyfile
import sys
import sysconfig

target = Path(sys.argv[1])
copyfile(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", target / "Python.txt")
bootloader = distribution("pyinstaller")
licence = next(f for f in bootloader.files if f.name == "COPYING.txt")
copyfile(licence.locate(), target / "PyInstaller.txt")
PY
# Strip local account names from both archives.
source_dir="papirus_folder_extras-$version"
tar -xzf "dist/$source_dir.tar.gz" -C "$stage"
for archive in "$source_dir" "$name"; do
    tar --owner=0 --group=0 --mode='u+rwX,go+rX,go-w' -czf "dist/$archive.tar.gz" -C "$stage" "$archive"
done
cd dist
sha256sum papirus-folder-extras "$name.tar.gz" "$source_dir.tar.gz" \
    "papirus_folder_extras-$version-py3-none-any.whl" > SHA256SUMS
sha256sum --check SHA256SUMS
