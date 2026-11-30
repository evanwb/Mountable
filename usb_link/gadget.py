"""USB controller discovery and handoff between gadgets. Requires root."""

import os
import subprocess
from pathlib import Path

from .config import RUN_DIR

CONFIGFS = Path(os.environ.get("USB_LINK_CONFIGFS", "/sys/kernel/config"))
UDC_DIR = Path(os.environ.get("USB_LINK_UDC_DIR", "/sys/class/udc"))
GADGETS = CONFIGFS / "usb_gadget"
PAUSED = RUN_DIR / "paused-gadgets"

# The OS image runs its own ADB gadget on the controller.
VENDOR_UNITS = ("cardputer-adb-hotplug.service", "adbd.service")


def _read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def _write(path, value):
    Path(path).write_text(f"{value}\n")


def find_udc():
    try:
        return next(iter(sorted(p.name for p in UDC_DIR.iterdir())), None)
    except OSError:
        return None


def host_devices(udc):
    """Devices on the USB bus of the gadget controller.

    The Cardputer Zero's internal hub is only connected to that controller
    when the Host/Slave switch is set to Host, so any device here means the
    port cannot act as a USB peripheral. Other controllers are left out: boards such as
    the Raspberry Pi 4 have their USB-A ports on a separate one.
    """
    found = []
    if not udc:
        return found
    try:
        controller = (UDC_DIR / udc / "device").resolve()
        entries = sorted(Path("/sys/bus/usb/devices").iterdir())
    except OSError:
        return found
    for dev in entries:
        if dev.name.startswith("usb") or not (dev / "idVendor").exists():
            continue
        if controller in dev.resolve().parents:
            found.append(f"{_read(dev / 'idVendor')}:{_read(dev / 'idProduct')}")
    return found


def _run(argv):
    return subprocess.run(argv, capture_output=True, text=True).returncode


def _systemctl(*args):
    return _run(["systemctl", *args]) == 0


def data_gadget_bound(udc):
    """Whether a bound gadget exposes storage or an Ethernet function."""
    data_functions = ("mass_storage.", "ncm.", "ecm.", "ecm_subset.", "rndis.", "eem.")
    for udc_file in GADGETS.glob("*/UDC"):
        if _read(udc_file) != udc:
            continue
        for function in udc_file.parent.glob("configs/*/*"):
            if function.is_symlink() and function.name.startswith(data_functions):
                return True
    return False


def pause_others(udc):
    paused = []
    for unit in VENDOR_UNITS:
        if _systemctl("is-active", "--quiet", unit):
            _systemctl("stop", unit)
            paused.append(f"unit {unit}")
    for gadget in GADGETS.iterdir():
        if _read(gadget / "UDC") == udc:
            try:
                _write(gadget / "UDC", "")
                paused.append(f"gadget {gadget.name}")
            except OSError:
                pass
    if paused:
        with PAUSED.open("a") as f:
            f.write("\n".join(paused) + "\n")


def resume_others():
    if not PAUSED.exists():
        return
    udc = find_udc()
    for line in reversed(PAUSED.read_text().split("\n")):
        kind, _, name = line.partition(" ")
        if kind == "unit":
            _systemctl("start", name)
        elif kind == "gadget" and udc:
            try:
                _write(GADGETS / name / "UDC", udc)
            except OSError:
                pass
    PAUSED.unlink(missing_ok=True)
