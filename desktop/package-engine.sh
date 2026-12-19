#!/bin/zsh
set -eu
cd "${0:A:h:h}"
build=${BUILD_DIR:-/private/tmp/idea-macbuild-19}
mkdir -p "$build"
export PYINSTALLER_CONFIG_DIR="$build/pyi"
export PYTHONPATH="${IDEA_BUILD_TOOLS:-/private/tmp/idea-macbuild-tools-19}"
.venv/bin/python -m PyInstaller --noconfirm --onedir --noupx --log-level WARN --name idea \
 --workpath "$build/work" --distpath "$build/engine" --specpath "$build" \
 --paths "$PWD" --add-data "$PWD/config/research.json:config" --add-data "$PWD/prompts:prompts" \
 --add-data "$PWD/mvp/batch.json:mvp" --add-data "$PWD/mvp/findings.json:mvp" \
 --hidden-import keyring.backends.macOS.api desktop/engine.py
