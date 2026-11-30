import errno
import importlib
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from usb_link import gadget, usbnet


class UsbNetTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(importlib.reload, usbnet)
        self.addCleanup(importlib.reload, gadget)
        self.enterContext(patch.dict(os.environ, {
            "USB_LINK_CONFIGFS": str(root / "config"),
            "USB_LINK_UDC_DIR": str(root / "udc"),
            "USB_LINK_NET_CLASS": str(root / "net"),
        }))
        importlib.reload(gadget)
        importlib.reload(usbnet)
        self.pid_file = root / "usbnet.pid"
        self.enterContext(patch.object(usbnet, "PID_FILE", self.pid_file))
        self.enterContext(patch.object(gadget, "PAUSED", root / "paused-gadgets"))
        usbnet.GADGETS.mkdir(parents=True)
        (usbnet.UDC_DIR / "test.udc").mkdir(parents=True)
        self.iface = usbnet.NET_CLASS / "usb0"
        self.iface.mkdir(parents=True)
        self.net_run = self.enterContext(patch.object(usbnet, "_run", return_value=0))
        self.gadget_run = self.enterContext(patch.object(gadget, "_run", return_value=0))
        self.enterContext(patch.object(gadget, "host_devices", return_value=[]))

        # configfs provides attributes and default subdirectories itself.
        # Remove their stand-ins when the owner directory is removed.
        rmdir = Path.rmdir

        def configfs_rmdir(directory):
            if directory.is_dir() and usbnet.GADGET in (directory, *directory.parents):
                for child in directory.iterdir():
                    if child.is_file() and not child.is_symlink():
                        child.unlink()
                    elif child.name in {"configs", "functions", "strings"} and child.is_dir():
                        rmdir(child)
            rmdir(directory)

        self.enterContext(patch.object(Path, "rmdir", configfs_rmdir))

    def test_up_builds_tree_and_starts_addressing_and_dhcp(self):
        state = usbnet.up()
        self.assertTrue(state["up"])
        self.assertEqual(state["iface"], "usb0")
        self.assertEqual(state["function"], "ncm")
        for attr, expected in {
            "UDC": "test.udc",
            "idVendor": "0x1d6b",
            "idProduct": "0x0104",
            "bcdUSB": "0x0200",
            "bDeviceClass": "0xEF",
            "bDeviceSubClass": "0x02",
            "bDeviceProtocol": "0x01",
            "strings/0x409/manufacturer": "CardputerZero",
            "strings/0x409/product": "USB network",
            "strings/0x409/serialnumber": gadget._read("/etc/machine-id", "0000000000000001"),
            "configs/c.1/MaxPower": "250",
            "functions/ncm.usb0/dev_addr": "02:55:00:00:00:01",
            "functions/ncm.usb0/host_addr": "02:55:00:00:00:02",
        }.items():
            with self.subTest(attr=attr):
                self.assertEqual((usbnet.GADGET / attr).read_text().strip(), expected)
        self.assertEqual((usbnet.CONF / "ncm.usb0").readlink(),
                         usbnet.GADGET / "functions" / "ncm.usb0")
        self.assertEqual(self.net_run.call_args_list, [
            call(["modprobe", "libcomposite"]),
            call(["ip", "link", "set", "usb0", "up"]),
            call(["ip", "addr", "replace", "10.55.0.1/24", "dev", "usb0"]),
            call([
                "dnsmasq", "--conf-file=/dev/null", "--port=0", "--interface=usb0",
                "--bind-dynamic", "--dhcp-authoritative", "--leasefile-ro",
                "--dhcp-range=10.55.0.2,10.55.0.2,255.255.255.0,1h",
                "--dhcp-option=3", "--dhcp-option=6", f"--pid-file={self.pid_file}",
            ]),
        ])

    def test_ecm_fallback(self):
        mkdir = Path.mkdir

        def no_ncm(path, *args, **kwargs):
            if path.name == "ncm.usb0":
                raise OSError(errno.ENOENT, "NCM unavailable")
            return mkdir(path, *args, **kwargs)

        with patch.object(Path, "mkdir", no_ncm):
            self.assertEqual(usbnet.up()["function"], "ecm")

    def test_down_removes_tree_and_restores_paused_gadgets(self):
        foreign = usbnet.GADGETS / "foreign"
        foreign.mkdir()
        (foreign / "UDC").write_text("test.udc\n")
        adb = foreign / "functions" / "ffs.adb"
        adb.mkdir(parents=True)
        conf = foreign / "configs" / "c.1"
        conf.mkdir(parents=True)
        (conf / adb.name).symlink_to(adb)
        usbnet.up()
        self.assertEqual((foreign / "UDC").read_text().strip(), "")
        self.pid_file.write_text("12345\n")
        with patch.object(os, "kill", side_effect=[None, None, ProcessLookupError]) as kill:
            self.assertFalse(usbnet.down()["up"])
            self.assertIn(call(12345, signal.SIGTERM), kill.call_args_list)
        self.assertFalse(self.pid_file.exists())
        self.assertFalse(usbnet.GADGET.exists())
        self.assertFalse(gadget.PAUSED.exists())
        self.assertEqual((foreign / "UDC").read_text().strip(), "test.udc")
        self.assertEqual(self.gadget_run.call_args_list, [
            call(["systemctl", "is-active", "--quiet", "cardputer-adb-hotplug.service"]),
            call(["systemctl", "stop", "cardputer-adb-hotplug.service"]),
            call(["systemctl", "is-active", "--quiet", "adbd.service"]),
            call(["systemctl", "stop", "adbd.service"]),
            call(["systemctl", "start", "adbd.service"]),
            call(["systemctl", "start", "cardputer-adb-hotplug.service"]),
        ])

    def test_bound_storage_and_network_gadgets_are_paused_and_restored(self):
        external = usbnet.GADGETS / "external"
        conf = external / "configs" / "c.1"
        conf.mkdir(parents=True)
        udc = external / "UDC"
        udc.write_text("test.udc\n")
        other_controller = usbnet.GADGETS / "other"
        other_controller.mkdir()
        other_udc = other_controller / "UDC"
        other_udc.write_text("other.udc\n")

        write = gadget._write

        def verify_handoff(path, value):
            if path == usbnet.GADGET / "UDC" and value:
                self.assertEqual(udc.read_text().strip(), "")
                self.gadget_run.assert_any_call(["systemctl", "stop", "adbd.service"])
            write(path, value)

        for name in ("mass_storage.usb0", "ncm.usb0", "ecm.usb0"):
            with self.subTest(name=name):
                function = external / "functions" / name
                function.mkdir(parents=True)
                link = conf / name
                link.symlink_to(function)
                with patch.object(gadget, "_write", side_effect=verify_handoff):
                    self.assertTrue(usbnet.up()["up"])
                self.assertEqual(udc.read_text().strip(), "")
                self.assertEqual(other_udc.read_text().strip(), "other.udc")
                self.assertFalse(usbnet.down()["up"])
                self.assertEqual(udc.read_text().strip(), "test.udc")
                self.assertTrue(link.is_symlink())
                link.unlink()

    def test_host_switch_refuses_before_touching_the_port(self):
        external = usbnet.GADGETS / "external"
        external.mkdir()
        udc = external / "UDC"
        udc.write_text("test.udc\n")
        gadget.host_devices.return_value = ["05e3:0610"]

        with self.assertRaisesRegex(usbnet.UsbNetError, "Host/Slave switch to Slave"):
            usbnet.up()
        self.assertEqual(udc.read_text().strip(), "test.udc")
        self.assertFalse(usbnet.GADGET.exists())
        self.net_run.assert_not_called()
        self.gadget_run.assert_not_called()

    def test_missing_controller_refuses_before_touching_the_port(self):
        (usbnet.UDC_DIR / "test.udc").rmdir()
        with self.assertRaisesRegex(usbnet.UsbNetError, "Host/Slave switch to Slave"):
            usbnet.up()
        self.assertFalse(usbnet.GADGET.exists())
        self.net_run.assert_not_called()
        self.gadget_run.assert_not_called()

    def test_second_up_is_refused(self):
        state = usbnet.up()
        self.net_run.reset_mock()
        self.gadget_run.reset_mock()
        with self.assertRaisesRegex(usbnet.UsbNetError, "already up"):
            usbnet.up()
        self.assertEqual(usbnet.status(), state)
        self.net_run.assert_not_called()
        self.gadget_run.assert_not_called()

    def test_down_when_already_down(self):
        self.assertEqual(usbnet.down(), usbnet.status())
        self.net_run.assert_not_called()
        self.gadget_run.assert_not_called()

    def test_clean_status(self):
        self.assertEqual(usbnet.status(), {
            "up": False, "iface": None, "function": None, "state": "unknown",
            "switch": "device", "device_ip": "10.55.0.1", "host_ip": "10.55.0.2",
            "dhcp": False,
        })

    def test_no_interface_rolls_back(self):
        self.iface.rmdir()
        with patch.object(usbnet.time, "sleep"):
            with self.assertRaisesRegex(usbnet.UsbNetError, "interface did not appear"):
                usbnet.up()
        self.assertFalse(usbnet.status()["up"])
        self.assertFalse(usbnet.GADGET.exists())
        self.gadget_run.assert_any_call(["systemctl", "start", "adbd.service"])

    def test_dhcp_failure_rolls_back(self):
        self.net_run.side_effect = lambda argv: int(argv[0] == "dnsmasq")
        with self.assertRaisesRegex(usbnet.UsbNetError, "dnsmasq"):
            usbnet.up()
        self.assertFalse(usbnet.status()["up"])
        self.assertFalse(usbnet.GADGET.exists())
        self.gadget_run.assert_any_call(["systemctl", "start", "adbd.service"])
