"""Interactive per-user setup. All privileged Android actions are scoped to one USB transport."""

import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time

LABEL = "local.usb.maclink"
DOMAIN = f"gui/{os.getuid()}"
TARGET = f"{DOMAIN}/{LABEL}"
BASE = Path.home() / "Library/Application Support/Mac USB Link"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
SOURCE = Path(__file__).resolve().parent
MANAGED = ("agent.py", "host.jar", "LICENSE", "NOTICE", "device")
LAUNCHCTL = "/bin/launchctl"


def run(args, required=True, timeout=15):
    reply = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if reply.returncode and required:
        raise RuntimeError(f"{Path(args[0]).name} {args[1]} 执行失败，请检查授权和工具版本。")
    return reply


def ask(question):
    with open("/dev/tty", encoding="utf8") as terminal:
        print(question, "[y/N] ", end="", flush=True)
        if terminal.readline().strip().lower() != "y":
            raise SystemExit("已取消。")


def usb_device(table):
    attached = []
    for row in table.splitlines():
        fields = row.split()
        if len(fields) < 2 or not any(item.startswith("usb:") for item in fields):
            continue
        if fields[1] != "device":
            raise RuntimeError("请先在手机上允许 USB 调试，并断开其他调试设备。")
        transport = next((item[13:] for item in fields if item.startswith("transport_id:")), "")
        if not transport.isdigit():
            raise RuntimeError("请更新 Android Platform-Tools。")
        attached.append((fields[0], transport))
    if len(attached) != 1:
        raise RuntimeError("请只连接一台安卓手机，使用数据线并允许 USB 调试。")
    return attached[0]


def daemon_plist(adb, java):
    return plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": [sys.executable, "-I", str(BASE / "agent.py")],
            "EnvironmentVariables": {"MACLINK_ADB": adb, "MACLINK_JAVA": java},
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 10,
            "ProcessType": "Background",
            "StandardOutPath": "/dev/null",
            "StandardErrorPath": "/dev/null",
        }
    )


def stop():
    if run([LAUNCHCTL, "print", TARGET], required=False).returncode == 0:
        run([LAUNCHCTL, "bootout", TARGET])
        for _ in range(50):
            if not (BASE / "usb.sock").exists():
                break
            time.sleep(0.1)
    (BASE / "ready").unlink(missing_ok=True)


def start():
    run([LAUNCHCTL, "enable", TARGET])
    run([LAUNCHCTL, "bootstrap", DOMAIN, str(PLIST)])
    for _ in range(80):
        if (BASE / "usb.sock").is_socket() and (BASE / "ready").is_file():
            return
        time.sleep(0.15)
    raise RuntimeError("未启动中继。请确认 Mac 已联网、能获取 IPv4 DNS，手机仍插着。")


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def install(serial, adb, java):
    BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
    BASE.chmod(0o700)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    payload = {BASE / n: (SOURCE / n).read_bytes() for n in MANAGED if n != "device"}
    payload[BASE / "device"] = (serial + "\n").encode()
    payload[PLIST] = daemon_plist(adb, java)
    existing = {p: p.read_bytes() for p in payload if p.exists()}
    running = run([LAUNCHCTL, "print", TARGET], required=False).returncode == 0
    stop()
    try:
        for path, data in payload.items():
            atomic(path, data)
        start()
    except BaseException:
        stop()
        for path in payload:
            if path in existing:
                atomic(path, existing[path])
            else:
                path.unlink(missing_ok=True)
        if running and PLIST in existing:
            run([LAUNCHCTL, "bootstrap", DOMAIN, str(PLIST)], required=False)
        raise


def main(argv):
    os.umask(0o077)
    if BASE.is_symlink() or PLIST.is_symlink():
        raise RuntimeError("安装位置是符号链接，已停止。")
    if argv == ["--uninstall"]:
        ask("停用登录助手并移除 Mac 上的配置及配对记录？手机应用和公共依赖会保留。")
        stop()
        PLIST.unlink(missing_ok=True)
        for name in MANAGED:
            (BASE / name).unlink(missing_ok=True)
        if BASE.exists() and not any(BASE.iterdir()):
            BASE.rmdir()
        print("Mac 助手已移除。手机端可在系统设置中卸载「Mac 上网」。")
        return
    if argv not in ([], ["--check"], ["--no-apk"]):
        raise RuntimeError("不支持的参数。")
    adb = os.environ["MACLINK_ADB"]
    java = os.environ["MACLINK_JAVA"]
    if len(os.fsencode(BASE / "usb.sock")) > 103:
        raise RuntimeError("用户目录路径过长，无法创建 macOS 本地套接字。")
    serial, tid = usb_device(run([adb, "devices", "-l"]).stdout)
    device = [adb, "-t", tid]
    api = run(device + ["shell", "getprop", "ro.build.version.sdk"]).stdout.strip()
    if not api.isdecimal() or int(api) < 29:
        raise RuntimeError("手机需要 Android 10 或更高版本。")
    if run(device + ["shell", "am", "get-current-user"]).stdout.strip() != "0":
        raise RuntimeError("请切换到设备主用户。")
    installed = run(device + ["shell", "pm", "path", LABEL], required=False).stdout.startswith(
        "package:"
    )
    print(
        f"已识别一台已授权的 Android 设备（API {api}）。手机 App {'已安装' if installed else '未安装'}。"
    )
    if (BASE / "device").exists() and (BASE / "device").read_text().strip() != serial:
        raise RuntimeError("这台 Mac 已配对其他手机。更换设备前先用 --uninstall 删除旧配对。")
    if argv == ["--check"]:
        print("基础环境检查通过。未安装或更新任何程序，未修改登录项。")
        return
    if argv == ["--no-apk"] and not installed:
        raise RuntimeError("请先安装发行版 APK，或不带 --no-apk 再运行。")
    print("仅将此手机的设备标识保存在 Mac 当前用户目录。登录助手会监听 USB 连接。")
    if not argv:
        ask("是否为这台手机安装或升级「Mac 上网」，并配置 Mac 登录助手？")
        r = run(device + ["install", "-r", str(SOURCE / "MacLink.apk")], required=False, timeout=150)
        if r.returncode or "Success" not in r.stdout + r.stderr:
            raise RuntimeError(
                "手机安装未完成。请检查手机安装提示、同名 APK 签名和版本。也可以手动安装后加 --no-apk。"
            )
    else:
        ask("是否配置 Mac 登录助手并配对当前手机？")
    install(serial, adb, java)
    print("Mac 助手已启动。请在手机打开「Mac 上网」，点「连接 Mac」，确认 VPN 请求后点「测试网络」。")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
