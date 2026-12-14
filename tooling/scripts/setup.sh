#!/usr/bin/env bash
# One-time setup: create the local .venv and install the runtime deps for the
# vendored edl tool. Safe to re-run.
#
# Usage: tooling/scripts/setup.sh [python-interpreter]
#   e.g. tooling/scripts/setup.sh            (uses `python3` from PATH)
#        tooling/scripts/setup.sh python3.12 (use a specific interpreter)
#
# In a cloud-synced folder, setup offers to create the virtualenv outside it
# and link .venv there. Set T440W_EXTERNAL_VENV=yes or no to answer without a
# prompt.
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

venv_dir=.venv
external_dir="$("$PYTHON_BIN" - "$DIR" <<'PY'
import sys
from pathlib import Path

repo = Path(sys.argv[1])
sys.path.insert(0, str(repo / "tooling/scripts"))
import t440w_install_lib as lib

if lib.looks_cloud_synced(repo) or lib.looks_cloud_synced(repo.resolve()):
    print(lib.external_venv_dir(repo))
PY
)"

if [[ -L .venv ]]; then
  venv_dir="$(readlink .venv)"
  echo ">> .venv links to $venv_dir"
elif [[ -n "$external_dir" ]]; then
  cat >&2 <<EOF
WARNING  this repository is in a cloud-synced folder:
         $DIR
         Python starts very slowly from a virtualenv inside it, and setup can
         appear to hang. A clone in a local folder works best. Setup can also
         create the virtualenv at
         $external_dir
         and link .venv to it.
EOF
  choice="${T440W_EXTERNAL_VENV:-}"
  if [[ -z "$choice" && -t 0 ]]; then
    prompt="Create the virtualenv outside the synced folder"
    [[ -e .venv ]] && prompt="$prompt and replace the existing .venv folder"
    read -r -p "$prompt? [Y/n] " choice
    choice="${choice:-y}"
  fi
  case "$choice" in
    [Yy]*)
      if [[ -e .venv ]]; then
        if [[ ! -f .venv/pyvenv.cfg ]]; then
          echo "error: .venv exists but is not a virtualenv; move it aside and rerun." >&2
          exit 1
        fi
        echo ">> Removing the old .venv inside the synced folder"
        # SECURITY-REVIEW: fixed repository-relative path, checked above to be
        # a virtualenv this script created.
        rm -rf .venv
      fi
      venv_dir="$external_dir"
      ;;
    *)
      echo ">> Keeping the virtualenv in .venv"
      ;;
  esac
fi

echo ">> Creating virtualenv in $venv_dir (using $PYTHON_BIN)"
mkdir -p "$(dirname "$venv_dir")"
"$PYTHON_BIN" -m venv "$venv_dir"
if [[ "$venv_dir" != .venv && ! -L .venv ]]; then
  ln -s "$venv_dir" .venv
  echo ">> Linked .venv to $venv_dir"
fi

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
