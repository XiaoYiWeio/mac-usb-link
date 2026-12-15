"""Run the real background process and JVM against synthetic USB plug events."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]

SIM = r"""
from pathlib import Path
import socket
import sys
import time

base = Path(__file__).resolve().parent
args = sys.argv[1:]
mapping = base / 'mapping'

if args[0] == 'track-devices':
    previous = None
    while True:
        event = (base/'event').read_text()
        if previous != event:
            previous = event
            data = (event+' device usb:0-4 transport_id:7\n').encode() if event else b''
            sys.stdout.buffer.write(f'{len(data):04x}'.encode()+data)
            sys.stdout.buffer.flush()
        time.sleep(.08)
else:
    assert args[:2] == ['-t','7'], 'unexpected transport'
    cmd = args[2:]
    if cmd[:3] == ['shell','pm','path']:
        print('package:/fixture/base.apk')
    elif cmd == ['reverse','--list']:
        if mapping.exists():
            print(mapping.read_text())
    elif cmd[:2] == ['reverse','--no-rebind']:
        mapping.write_text("UsbTest "+cmd[2]+" "+cmd[3])
    elif cmd[:2] == ['reverse','--remove']:
        mapping.unlink()
    elif cmd[:3] == ['shell','am','broadcast']:
        path = mapping.read_text().split("localfilesystem:",1)[1]
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(3)
            client.connect(path)
            client.sendall(cmd[-1].encode())
            assert len(client.recv(4)) == 4
        print('Broadcast completed: result=1')
    else:
        sys.exit(4)
"""


class Attach(unittest.TestCase):
    def test_track_attach_remove_reattach(self):
        def wait_until(fn):
            for _ in range(80):
                if fn():
                    return
                time.sleep(0.1)
            self.fail("background task did not reach expected state")

        with tempfile.TemporaryDirectory(dir="/tmp") as parent:
            base = Path(parent) / "Mac USB Link"
            base.mkdir()
            adb = base / "adb"
            adb.write_text("#!/usr/bin/env python3\n" + SIM)
            adb.chmod(0o700)
            event = base / "event"
            event.write_text("unpaired")
            (base / "device").write_text("fixture")
            shutil.copyfile(ROOT / "build/host.jar", base / "host.jar")
            stub = (
                (ROOT / "mac/agent.py")
                .read_text()
                .replace("dns = resolvers()", 'dns = ("192.0.2.1", "192.0.2.2")')
            )
            (base / "agent.py").write_text(stub)
            env = dict(os.environ, MACLINK_ADB=str(adb), MACLINK_JAVA=shutil.which("java") or "java")
            p = subprocess.Popen([sys.executable, "-I", str(base / "agent.py")], env=env)
            try:
                time.sleep(0.4)
                self.assertFalse((base / "usb.sock").exists())
                for _ in range(2):
                    event.write_text("fixture")
                    wait_until(lambda: (base / "ready").exists())
                    self.assertTrue((base / "usb.sock").is_socket())
                    event.write_text("")
                    # The ADB mapping is removed before the process unlinks the socket.
                    wait_until(
                        lambda: not (base / "mapping").exists() and not (base / "usb.sock").exists()
                    )
                    self.assertFalse((base / "ready").exists())
                    self.assertFalse((base / "usb.sock").exists())
            finally:
                p.terminate()
                p.wait(timeout=8)
