#!/usr/bin/env bash
# One-time setup: create the local .venv and install the runtime deps for the
# vendored edl tool. Safe to re-run.
#
# Usage: tooling/scripts/setup.sh [python-interpreter]
#   e.g. tooling/scripts/setup.sh            (uses `python3` from PATH)
#        tooling/scripts/setup.sh python3.12 (use a specific interpreter)
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$DIR"

PYTHON_BIN="${1:-python3}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "error: '$PYTHON_BIN' not found. Install Python 3, or pass an interpreter path." >&2
  exit 1
fi

if ! "$PYTHON_BIN" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "error: Python 3.11 or newer is required; $PYTHON_BIN is $("$PYTHON_BIN" --version 2>&1)." >&2
  echo "Install a newer Python, or pass its path: tooling/scripts/setup.sh python3.12" >&2
  exit 1
fi

echo ">> Creating virtualenv in .venv (using $PYTHON_BIN)"
"$PYTHON_BIN" -m venv .venv

echo ">> Upgrading pip"
.venv/bin/python -m pip install --quiet --upgrade pip

echo ">> Installing runtime dependencies (requirements.txt)"
.venv/bin/python -m pip install -r requirements.txt

# Older requirements.txt files listed the unrelated PyPI package "usb"
# (a browser-history tool); pyusb provides the usb module.
if .venv/bin/python -m pip show --quiet usb >/dev/null 2>&1; then
  echo ">> Removing the unrelated 'usb' package left by an older requirements.txt"
  .venv/bin/python -m pip uninstall --yes --quiet usb
fi

echo ">> Verifying the vendored edl tool loads"
PYTHONPATH="$DIR/tooling/vendor" .venv/bin/python -m edlclient.edl --help >/dev/null

cat <<'EOF'

Setup complete.

Next step: run the guided installer, which checks the phone, backs it up and
installs the release:

  tooling/scripts/install-release.sh

Read docs/guides/install.md first. On Linux it also explains the udev rule
the phone needs in EDL mode.
EOF
