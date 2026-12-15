"""Offline release and pairing checks. No device, launch agent or internet access required."""

import base64
import hashlib
import io
import os
from pathlib import Path
import plistlib
import secrets
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mac"))
os.environ.setdefault("MACLINK_ADB", "/fake/adb")
os.environ.setdefault("MACLINK_JAVA", "java")
import agent
import setup


def fixture(serial="fake-A", status="device", tid="23"):
    return f"{serial} {status} usb:1-4 model:Test transport_id:{tid}\n"


class Pairing(unittest.TestCase):
    def test_single_permitted_usb(self):
        wireless = "phone.lan:5555 device product:fake transport_id:42\n"
        self.assertEqual(setup.usb_device(wireless + fixture()), ("fake-A", "23"))
        self.assertEqual(
            agent.transport(wireless + fixture() + fixture("fake-B", tid="99"), "fake-B"), "99"
        )
        self.assertIsNone(agent.transport(fixture(), "fake-B"))
        self.assertIsNone(agent.transport(wireless, "phone.lan:5555"))

    def test_no_selection_without_one_authorized_device(self):
        for case in (
            "",
            fixture(status="unauthorized"),
            fixture(status="offline"),
            fixture() + fixture("fake-B"),
            fixture(tid="invalid"),
        ):
            with self.subTest(table=case), self.assertRaises(RuntimeError):
                setup.usb_device(case)

    def test_paths_with_spaces(self):
        bridge = agent.Bridge("23", ("192.0.2.1", "192.0.2.2"))
        line = "UsbFfs " + agent.CHANNEL + " " + agent.TARGET + "\n"
        with patch.object(bridge, "adb", return_value=line):
            self.assertTrue(bridge.mapped())
        with patch.object(bridge, "adb", return_value=line.replace(agent.TARGET, "tcp:8080")):
            self.assertFalse(bridge.mapped())

    def test_network_resolver_selection(self):
        data = "nameserver[0] : ::1\n nameserver[1] : 10.1.2.3\n nameserver[2] : 10.1.2.3\n"
        with patch.object(agent, "command", return_value=data):
            self.assertEqual(agent.resolvers(), ("10.1.2.3", "10.1.2.3"))

    def test_config(self):
        config = plistlib.loads(setup.daemon_plist("/usr/local/bin/adb", "/path with spaces/java"))
        self.assertEqual(config["EnvironmentVariables"]["MACLINK_JAVA"], "/path with spaces/java")
        self.assertEqual(config["EnvironmentVariables"]["MACLINK_ADB"], "/usr/local/bin/adb")
        self.assertTrue(config["RunAtLoad"])


class TempInstallation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.base = self.path / "Test Link"
        self.plist = self.path / "launch" / "test.plist"
        for name in ("agent.py", "host.jar", "LICENSE", "NOTICE"):
            (self.path / name).write_bytes(b"fixture")
        switches = patch.multiple(setup, BASE=self.base, PLIST=self.plist, SOURCE=self.path)
        switches.start()
        self.addCleanup(switches.stop)

    def test_refuse_another_serial_before_install(self):
        self.base.mkdir()
        (self.base / "device").write_text("paired")

        def fake(argv, **kw):
            self.assertNotIn("install", argv)
            return subprocess.CompletedProcess(
                argv,
                0,
                {"-l": fixture("unknown"), "ro.build.version.sdk": "35", "get-current-user": "0"}.get(
                    argv[-1], ""
                ),
            )

        with (
            patch.object(setup, "run", side_effect=fake),
            self.assertRaisesRegex(RuntimeError, "已配对"),
        ):
            setup.main([])

    def test_install_uninstall_preserves_other_files(self):
        with patch.object(setup, "run"), patch.object(setup, "start"), patch.object(setup, "ask"):
            setup.install("example", "/adb", "/java")
            self.assertTrue(self.plist.is_file())
            self.assertEqual((self.base / "device").read_text().strip(), "example")
            self.assertEqual((self.base / "device").stat().st_mode & 0o777, 0o600)
            (self.base / "keep").touch()
            setup.main(["--uninstall"])
            self.assertFalse(self.plist.exists())
            self.assertEqual(list(self.base.iterdir()), [self.base / "keep"])

    def test_rollback(self):
        self.base.mkdir()
        (self.base / "agent.py").write_bytes(b"previous")
        with patch.object(setup, "run"), patch.object(setup, "start", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                setup.install("example", "/adb", "/java")
        self.assertEqual((self.base / "agent.py").read_bytes(), b"previous")
        self.assertFalse(self.plist.exists())
        self.assertFalse((self.base / "device").exists())


class Release(unittest.TestCase):
    def test_release_file_list_and_hash(self):
        script = (ROOT / "dist/MacUSBLink-setup.sh").read_bytes()
        stub, b64 = script.split(b"\n__MACLINK_PAYLOAD__\n", 1)
        payload = base64.b64decode(b64)
        self.assertIn(hashlib.sha256(payload).hexdigest().encode(), stub)
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as tf:
            self.assertEqual(
                sorted(tf.getnames()),
                sorted(["agent.py", "setup.py", "MacLink.apk", "host.jar", "LICENSE", "NOTICE"]),
            )
            self.assertEqual(
                tf.extractfile("MacLink.apk").read(), (ROOT / "dist/MacLink.apk").read_bytes()
            )
            for entry in tf.getmembers():
                self.assertFalse(entry.uname or entry.gname)
                self.assertTrue(entry.isfile())

    @unittest.skipUnless(sys.platform == "darwin" and os.getuid() != 0, "requires a Mac desktop user")
    def test_corrupt_installer_refuses_to_run(self):
        script = (ROOT / "dist/MacUSBLink-setup.sh").read_bytes()
        stub, data = script.split(b"\n__MACLINK_PAYLOAD__\n", 1)
        corrupt = (b"A" if data[:1] != b"A" else b"B") + data[1:]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad download.sh"
            path.write_bytes(stub + b"\n__MACLINK_PAYLOAD__\n" + corrupt)
            reply = subprocess.run(["/bin/bash", str(path), "--check"], capture_output=True, text=True)
            self.assertNotEqual(reply.returncode, 0)
            self.assertIn("安装包不完整", reply.stderr)

    def test_private_socket(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as d:
            path = Path(d) / "Helper test.sock"
            key = secrets.token_hex(32).encode()
            proc = subprocess.Popen(
                [
                    agent.JAVA,
                    "-cp",
                    str(ROOT / "build/host.jar"),
                    "com.genymobile.gnirehtet.relay.UsbHost",
                    str(path),
                    "192.0.2.1",
                    "192.0.2.2",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
            )
            try:
                proc.stdin.write(key + b"\n")
                proc.stdin.close()
                for _ in range(100):
                    if path.is_socket():
                        break
                    time.sleep(0.05)
                self.assertTrue(path.is_socket())
                for token in [b"0" * 64, key, key]:
                    with socket.socket(socket.AF_UNIX) as client:
                        client.settimeout(3)
                        client.connect(str(path))
                        client.sendall(token)
                        self.assertEqual(len(client.recv(4)), 4 if token == key else 0)
            finally:
                agent.stop_process(proc)


if __name__ == "__main__":
    unittest.main()
