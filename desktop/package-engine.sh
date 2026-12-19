#!/bin/zsh
set -eu
cd "${0:A:h:h}"
build=${BUILD_DIR:-"${TMPDIR:-/tmp}/idea-workbench-build"}
mkdir -p "$build"
export PYINSTALLER_CONFIG_DIR="$build/pyi"
export PYTHONPATH="${IDEA_BUILD_TOOLS:-}"
.venv/bin/python -m PyInstaller --noconfirm --onedir --noupx --log-level WARN --name idea \
 --workpath "$build/work" --distpath "$build/engine" --specpath "$build" \
 --paths "$PWD" --add-data "$PWD/config/research.json:config" --add-data "$PWD/prompts:prompts" \
 --add-data "$PWD/samples/batch.json:samples" --add-data "$PWD/samples/findings.json:samples" \
 --hidden-import keyring.backends.macOS.api desktop/engine.py
