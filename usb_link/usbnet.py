"""USB Ethernet gadget and its private DHCP service. Requires root."""

import os
import signal
import subprocess
import time
from pathlib import Path

from . import gadget
from .config import RUN_DIR

CONFIGFS = Path(os.environ.get("USB_LINK_CONFIGFS", "/sys/kernel/config"))
UDC_DIR = Path(os.environ.get("USB_LINK_UDC_DIR", "/sys/class/udc"))
NET_CLASS = Path(os.environ.get("USB_LINK_NET_CLASS", "/sys/class/net"))
GADGET_NAME = "usb_link"
DEVICE_IP = "10.55.0.1"
HOST_IP = "10.55.0.2"
PREFIX = 24
IFACE_PREFERRED = "usb0"

GADGETS = CONFIGFS / "usb_gadget"
GADGET = GADGETS / GADGET_NAME
CONF = GADGET / "configs" / "c.1"
FUNCTIONS = ("ncm", "ecm")
PID_FILE = RUN_DIR / "usbnet.pid"


class UsbNetError(Exception):
    pass


def _run(argv: list[str], *, timeout: float = 20.0) -> int:
    return subprocess.run(argv, capture_output=True, timeout=timeout).returncode


def _checked(argv):
    if _run(argv) != 0:
        raise UsbNetError(f"Could not run {' '.join(argv[:2])}")


def _iface():
    if (NET_CLASS / IFACE_PREFERRED).exists():
        return IFACE_PREFERRED
    return next((p.name for p in sorted(NET_CLASS.glob("usb*")) if p.exists()), None)


def _dhcp_pid():
    try:
        pid = int(PID_FILE.read_text())
        if pid > 1:
            os.kill(pid, 0)
            return pid
    except (OSError, ValueError):
        pass
    return None


def status() -> dict:
    bound = gadget._read(GADGET / "UDC")
    udc = bound or gadget.find_udc()
    return {
        "up": bool(bound),
        "iface": _iface() if bound else None,
        "function": next((name for name in FUNCTIONS if (CONF / f"{name}.usb0").is_symlink()), None),
        "state": gadget._read(UDC_DIR / udc / "state", "unknown") if udc else "none",
        "switch": "host" if gadget.host_devices(udc) else "device" if udc else "unknown",
        "device_ip": DEVICE_IP,
        "host_ip": HOST_IP,
        "dhcp": bool(bound and _dhcp_pid()),
    }


def _create_gadget():
    GADGET.mkdir()
    for attr, value in (
        ("idVendor", "0x1d6b"), ("idProduct", "0x0104"), ("bcdUSB", "0x0200"),
        ("bDeviceClass", "0xEF"), ("bDeviceSubClass", "0x02"), ("bDeviceProtocol", "0x01"),
    ):
        gadget._write(GADGET / attr, value)

    strings = GADGET / "strings" / "0x409"
    strings.mkdir(parents=True)
    gadget._write(strings / "manufacturer", "CardputerZero")
    gadget._write(strings / "product", "USB network")
    gadget._write(strings / "serialnumber", gadget._read("/etc/machine-id", "0000000000000001"))

    CONF.mkdir(parents=True)
    gadget._write(CONF / "MaxPower", "250")
    functions = GADGET / "functions"
    functions.mkdir(exist_ok=True)
    function = functions / "ncm.usb0"
    try:
        function.mkdir()
    except OSError:
        function = functions / "ecm.usb0"
        function.mkdir()
    compatible_id = function / "os_desc" / "interface.ncm" / "compatible_id"
    if compatible_id.exists():
        gadget._write(compatible_id, "WINNCM")
    gadget._write(function / "dev_addr", "02:55:00:00:00:01")
    gadget._write(function / "host_addr", "02:55:00:00:00:02")
    (CONF / function.name).symlink_to(function)


def up() -> dict:
    for previous in ("mountable", "mountable_net"):
        if gadget._read(GADGETS / previous / "UDC"):
            raise UsbNetError("Reboot to release the old Mountable USB mode.")
    if status()["up"]:
        raise UsbNetError("USB network is already up.")
    udc = gadget.find_udc()
    if not udc or gadget.host_devices(udc):
        raise UsbNetError("Set the Host/Slave switch to Slave and plug the cable into USB-C2.")

    # An unbound tree can be left behind if the service was interrupted.
    if GADGET.exists() or PID_FILE.exists():
        down()
    paused = False
    try:
        _run(["modprobe", "libcomposite"])
        if not GADGETS.is_dir():
            _run(["mount", "-t", "configfs", "none", str(CONFIGFS)])
        if not GADGETS.is_dir():
            raise UsbNetError("Kernel has no USB gadget support.")
        _create_gadget()
        paused = True
        gadget.pause_others(udc)
        gadget._write(GADGET / "UDC", udc)

        for _ in range(40):
            iface = _iface()
            if iface:
                break
            time.sleep(0.05)
        else:
            raise UsbNetError("USB Ethernet interface did not appear.")

        _checked(["ip", "link", "set", iface, "up"])
        _checked(["ip", "addr", "replace", f"{DEVICE_IP}/{PREFIX}", "dev", iface])
        _checked([
            "dnsmasq", "--conf-file=/dev/null", "--port=0", f"--interface={iface}",
            "--bind-dynamic", "--dhcp-authoritative", "--leasefile-ro",
            f"--dhcp-range={HOST_IP},{HOST_IP},255.255.255.0,1h",
            "--dhcp-option=3", "--dhcp-option=6", f"--pid-file={PID_FILE}",
        ])
    except (UsbNetError, OSError, subprocess.TimeoutExpired) as e:
        _teardown(resume=paused)
        if isinstance(e, UsbNetError):
            raise
        raise UsbNetError(f"Could not start USB network: {e}") from e
    return status()


def _stop_dhcp():
    pid = _dhcp_pid()
    try:
        if pid is not None:
            os.kill(pid, signal.SIGTERM)
            deadline = time.monotonic() + 2
            while _dhcp_pid() == pid:
                if time.monotonic() >= deadline:
                    os.kill(pid, signal.SIGKILL)
                    break
                time.sleep(0.05)
    except ProcessLookupError:
        pass
    finally:
        PID_FILE.unlink(missing_ok=True)


def _teardown(*, resume):
    _stop_dhcp()
    if GADGET.is_dir():
        try:
            gadget._write(GADGET / "UDC", "")
        except OSError:
            pass
        for name in FUNCTIONS:
            (CONF / f"{name}.usb0").unlink(missing_ok=True)
        for directory in (
            *(GADGET / "functions" / f"{name}.usb0" for name in FUNCTIONS),
            CONF / "strings" / "0x409", CONF,
            GADGET / "strings" / "0x409", GADGET,
        ):
            try:
                directory.rmdir()
            except OSError:
                pass
    if resume:
        gadget.resume_others()


def down() -> dict:
    if GADGET.is_dir() or PID_FILE.exists():
        _teardown(resume=True)
    return status()
