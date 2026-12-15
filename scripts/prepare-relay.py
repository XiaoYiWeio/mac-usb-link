"""Build the pinned Gnirehtet relay from source. No bundled ADB, Android SDK or JVM."""

import sys
from pathlib import Path
from zipfile import ZipFile

prefix = "gnirehtet-2.5.1/relay-java/src/main/java/com/genymobile/gnirehtet/relay/"
patches = {
    "Router.java": (
        "Connection connection = find(id);",
        'if (!UsbHost.allowed(id)) throw new IOException("Local destination");\n'
        "        Connection connection = find(id);",
    ),
    "AbstractConnection.java": (
        "return ip == LOCALHOST_FORWARD ? InetAddress.getLoopbackAddress() : Net.toInetAddress(ip);",
        "return UsbHost.destination(ip);",
    ),
}
with ZipFile(sys.argv[1]) as archive:
    for name in archive.namelist():
        if not name.startswith(prefix) or not name.endswith(".java"):
            continue
        file = Path(name).name
        if file in ("TunnelServer.java", "Relay.java", "CommandExecutionException.java"):
            continue
        data = archive.read(name).decode()
        if file in patches:
            old, new = patches.pop(file)
            if data.count(old) != 1:
                raise ValueError("Unexpected upstream code in " + file)
            data = (
                "// Changed by Mac USB Link: Mac DNS mapping and destination restrictions.\n"
                + data.replace(old, new)
            )
        (Path(sys.argv[2]) / file).write_text(data)
if patches:
    raise ValueError("Missing upstream source files")
