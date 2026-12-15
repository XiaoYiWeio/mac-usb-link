"""USB-only launch agent. No traffic logging or public listening socket."""

import ipaddress
import os
from pathlib import Path
import re
import secrets
import select
import signal
import subprocess as sp
import time

BASE = Path(__file__).resolve().parent
ADB = os.environ["MACLINK_ADB"]
JAVA = os.environ["MACLINK_JAVA"]

SOCK = BASE / "usb.sock"
READY = BASE / "ready"
CHANNEL = "localabstract:maclink_v1"
TARGET = "localfilesystem:" + str(SOCK)
PACKAGE = "local.usb.maclink"
STOP = False
os.umask(0o077)


def close_program(*_):
    global STOP
    STOP = True


def command(args):
    try:
        r = sp.run(args, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True, timeout=7)
        return r.stdout if r.returncode == 0 else None
    except (OSError, sp.TimeoutExpired):
        return None


def resolvers():
    candidates = command(["/usr/sbin/scutil", "--dns"]) or ""
    ips = []
    for s in re.findall(r"nameserver\[\d+\]\s*:\s*([0-9.]+)\s*$", candidates, re.M):
        try:
            ip = ipaddress.IPv4Address(s)
        except ValueError:
            continue
        if not (ip.is_multicast or ip.is_unspecified) and s not in ips:
            ips.append(s)
    return tuple((ips * 2)[:2])


def transport(table, serial):
    for row in table.splitlines():
        cols = row.split()
        if cols[:2] != [serial, "device"] or not any(c.startswith("usb:") for c in cols):
            continue
        for c in cols:
            if c.startswith("transport_id:") and c[13:].isdigit():
                return c[13:]
    return None


def stop_process(p):
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=3)
        except sp.TimeoutExpired:
            p.kill()
            p.wait()


class Bridge:
    def __init__(self, tid, dns):
        self.tid, self.dns = tid, dns
        self.java = None

    def adb(self, *args):
        return command([ADB, "-t", self.tid, *args])

    def mapped(self):
        return any(
            row.split(None, 2)[-2:] == [CHANNEL, TARGET]
            for row in (self.adb("reverse", "--list") or "").splitlines()
        )

    def start(self):
        if not (self.adb("shell", "pm", "path", PACKAGE) or "").startswith("package:"):
            return False
        if SOCK.exists():
            if not SOCK.is_socket():
                return False
            SOCK.unlink()
        token = secrets.token_hex(32)
        self.java = sp.Popen(
            [
                JAVA,
                "-Xms12m",
                "-Xmx128m",
                "-cp",
                str(BASE / "host.jar"),
                "com.genymobile.gnirehtet.relay.UsbHost",
                str(SOCK),
                *self.dns,
            ],
            stdin=sp.PIPE,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        self.java.stdin.write((token + "\n").encode("ascii"))
        self.java.stdin.close()
        for _ in range(70):
            if self.java.poll() is not None or STOP:
                return False
            if SOCK.is_socket():
                break
            time.sleep(0.07)
        if not SOCK.is_socket():
            return False
        if not self.mapped() and self.adb("reverse", "--no-rebind", CHANNEL, TARGET) is None:
            return False
        if not self.mapped():
            return False
        # The Android entry points require the privileged DUMP permission.
        action = (
            self.adb(
                "shell",
                "am",
                "broadcast",
                "--user",
                "0",
                "--include-stopped-packages",
                "-n",
                PACKAGE + "/.Cable",
                "--es",
                "ticket",
                token,
            )
            or ""
        )
        if "result=1" not in action:
            launched = self.adb(
                "shell", "am", "start", "--user", "0", "-n", PACKAGE + "/.Wake", "--es", "ticket", token
            )
            if launched is None or "Error:" in launched:
                return False
        READY.touch(mode=0o600)
        return True

    def close(self):
        READY.unlink(missing_ok=True)
        stop_process(self.java)
        if self.mapped():
            self.adb("reverse", "--remove", CHANNEL)
        if SOCK.is_socket():
            SOCK.unlink()


def track(serial):
    proc = sp.Popen([ADB, "track-devices", "-l"], stdout=sp.PIPE, stderr=sp.DEVNULL)
    data = b""
    tid = None
    bridge = None
    next_check = 0
    try:
        while not STOP:
            if select.select([proc.stdout], [], [], 2)[0]:
                part = os.read(proc.stdout.fileno(), 65536)
                if not part:
                    return
                data += part
                while len(data) >= 4:
                    length = int(data[:4], 16)
                    if len(data) < length + 4:
                        break
                    tid = transport(data[4 : length + 4].decode("utf8", "replace"), serial)
                    data = data[length + 4 :]
                    next_check = 0
            if bridge and (bridge.tid != tid or bridge.java.poll() is not None):
                bridge.close()
                bridge = None
            if tid and time.monotonic() >= next_check:
                next_check = time.monotonic() + 25
                dns = resolvers()
                if bridge and ((dns and dns != bridge.dns) or not bridge.mapped()):
                    bridge.close()
                    bridge = None
                if not bridge and dns:
                    bridge = Bridge(tid, dns)
                    if not bridge.start():
                        bridge.close()
                        bridge = None
                        next_check = time.monotonic() + 8
    finally:
        if bridge:
            bridge.close()
        stop_process(proc)


if __name__ == "__main__":
    READY.unlink(missing_ok=True)
    signal.signal(signal.SIGTERM, close_program)
    signal.signal(signal.SIGINT, close_program)
    while not STOP:
        try:
            track((BASE / "device").read_text().strip())
        except (ValueError, OSError):
            pass
        if not STOP:
            time.sleep(4)
