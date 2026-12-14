#!/usr/bin/env bash
# Check whether the phone is visible in EDL mode (Qualcomm 9008).
#
# Note: on macOS `system_profiler SPUSBDataType` often does NOT list the 9008
# device, so we ask pyusb/libusb directly, which is reliable.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$DIR/.venv/bin/python"

if [[ ! -x "$PY" ]]; then
  echo "error: $PY not found. Run tooling/scripts/setup.sh first." >&2
  exit 1
fi

exec "$PY" - <<'PY'
import os
import sys
try:
    import usb.core
except Exception as e:
    print("error: pyusb not available:", e)
    sys.exit(2)

try:
    dev = usb.core.find(idVendor=0x05c6, idProduct=0x9008)
except usb.core.NoBackendError:
    print("error: the libusb library was not found.")
    if sys.platform == "darwin":
        print("- Install it with: brew install libusb")
        print("- On Apple silicon, if it is installed but still not found, run with")
        print("  DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib")
    else:
        print("- Debian/Ubuntu: sudo apt install libusb-1.0-0")
        print("- Fedora: sudo dnf install libusb1")
    sys.exit(2)

if dev is not None:
    node = f"/dev/bus/usb/{dev.bus:03d}/{dev.address:03d}"
    if (
        sys.platform.startswith("linux")
        and os.path.exists(node)
        and not os.access(node, os.R_OK | os.W_OK)
    ):
        print(f"FOUND, but this user cannot open the EDL device ({node}).")
        print("Install the udev rule, then unplug and reconnect the phone:")
        print("  sudo cp tooling/linux/51-edl.rules /etc/udev/rules.d/")
        print("  sudo udevadm control --reload-rules && sudo udevadm trigger")
        sys.exit(3)
    print("OK: Qualcomm EDL device detected (05c6:9008). Ready for edl commands.")
    sys.exit(0)

print("NOT FOUND: no 05c6:9008 device.")
print("- Make sure the phone is in EDL mode (see README: Entering EDL mode).")
print("- Use a data-capable USB cable and a direct port (not a hub).")
sys.exit(1)
PY
