#!/usr/bin/env bash
# Check a booted release over non-root ADB.
#
# Usage: tooling/scripts/verify-post-boot.sh [expectations.json]
#   default: tooling/releases/<supported release>-postboot.json
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$DIR/.venv/bin/python"
[[ -x "$PY" ]] || PY=python3
EXPECTATIONS="${1:-}"

command -v adb >/dev/null 2>&1 || {
  echo "error: adb is not installed" >&2
  exit 1
}

expected() {
  "$PY" - "$DIR/tooling/scripts" "$1" "$EXPECTATIONS" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import t440w_install_lib as lib

path = Path(sys.argv[3]) if sys.argv[3] else None
print(lib.load_postboot_expectations(path)[sys.argv[2]])
PY
}

expected_slot="$(expected slot_suffix)"
expected_sdk="$(expected sdk)"
expected_abi="$(expected abi)"
expected_fingerprint="$(expected fingerprint)"

echo ">> Waiting for ADB. Allow USB debugging on the phone if it asks."
adb wait-for-device

prop() {
  adb shell getprop "$1" | tr -d '\r'
}

check() {
  local label="$1" actual="$2" expected="$3"
  if [[ "$actual" != "$expected" ]]; then
    echo "FAIL  $label: '$actual' (expected '$expected')" >&2
    return 1
  fi
  echo "OK    $label: $actual"
}

failures=0
check slot "$(prop ro.boot.slot_suffix)" "$expected_slot" ||
  failures=$((failures + 1))
check sdk "$(prop ro.build.version.sdk)" "$expected_sdk" ||
  failures=$((failures + 1))
check abi "$(prop ro.product.cpu.abi)" "$expected_abi" ||
  failures=$((failures + 1))
check debuggable "$(prop ro.debuggable)" "0" || failures=$((failures + 1))
check force_debuggable "$(prop ro.force_debuggable)" "" ||
  failures=$((failures + 1))
check adb_root_prop "$(prop service.adb.root)" "0" ||
  failures=$((failures + 1))
check selinux "$(adb shell getenforce | tr -d '\r')" "Enforcing" ||
  failures=$((failures + 1))

before="$(adb shell id | tr -d '\r')"
[[ "$before" == uid=2000* ]] || {
  echo "FAIL  adb identity before adb root: $before" >&2
  failures=$((failures + 1))
}

adb root >/dev/null 2>&1 || true
adb wait-for-device
after="$(adb shell id | tr -d '\r')"
[[ "$after" == uid=2000* ]] || {
  echo "FAIL  adb identity after adb root: $after" >&2
  failures=$((failures + 1))
}
[[ "$after" == uid=2000* ]] && echo "OK    adb remains shell (uid 2000)"

su_output="$(adb shell 'su -c id >/dev/null 2>&1; echo $?' | tr -d '\r')"
[[ "$su_output" != "0" ]] || {
  echo "FAIL  shell was granted su" >&2
  failures=$((failures + 1))
}
[[ "$su_output" != "0" ]] && echo "OK    shell su denied"

fingerprint="$(prop ro.build.fingerprint)"
check fingerprint "$fingerprint" "$expected_fingerprint" ||
  failures=$((failures + 1))

if ((failures)); then
  echo "error: $failures post-boot check(s) failed" >&2
  exit 1
fi

echo "Post-boot security checks passed. Verify the display and physical keys."
