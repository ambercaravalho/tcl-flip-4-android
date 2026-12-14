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

echo ">> Installing optional packages (requirements-optional.txt)"
if ! .venv/bin/python -m pip install --quiet -r requirements-optional.txt; then
  echo "note: the optional capstone/keystone-engine packages did not install." >&2
  echo "      The installer works without them; edl only prints a 'library is missing (optional)' notice." >&2
fi

# Packages older requirements.txt files installed: "usb" is an unrelated
# browser-history tool (pyusb provides the usb module), and "docopt" 0.6.2 is
# replaced by docopt-ng, which provides the same module.
for stale in usb docopt; do
  if .venv/bin/python -m pip show --quiet "$stale" >/dev/null 2>&1; then
    echo ">> Removing '$stale', left by an older requirements.txt"
    .venv/bin/python -m pip uninstall --yes --quiet "$stale"
  fi
done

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
