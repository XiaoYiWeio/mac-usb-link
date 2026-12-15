"""Make a single Mac installer with explicit inputs. Never package the local device file or signing key."""

import base64
import gzip
import hashlib
from io import BytesIO
from pathlib import Path
import shutil
import tarfile

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
DIST.mkdir(exist_ok=True)
files = ["LICENSE", "NOTICE", "mac/agent.py", "mac/setup.py", "build/host.jar", "build/MacLink.apk"]
buf = BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tar:
    for relative in files:
        path = ROOT / relative
        if path.is_symlink() or not path.is_file():
            raise ValueError(relative)
        data = path.read_bytes()
        info = tarfile.TarInfo(path.name)
        info.mode, info.size = 0o600, len(data)
        tar.addfile(info, BytesIO(data))
bundle = gzip.compress(buf.getvalue(), mtime=0)
script = (
    (ROOT / "scripts/setup.stub").read_text().replace("@@HASH@@", hashlib.sha256(bundle).hexdigest())
)
assert script.endswith("__MACLINK_PAYLOAD__\n")
setup = DIST / "MacUSBLink-setup.sh"
setup.write_bytes(script.encode() + base64.encodebytes(bundle))
setup.chmod(0o755)
apk = DIST / "MacLink.apk"
shutil.copyfile(ROOT / "build" / apk.name, apk)
(DIST / "SHA256SUMS").write_text(
    "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in (setup, apk))
)
print("Created", setup.name, apk.name, "and SHA256SUMS")
