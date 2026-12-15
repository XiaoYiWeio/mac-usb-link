#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p .cache build
archive=.cache/gnirehtet-2.5.1.zip
if [[ ! -s "$archive" ]]; then
  curl -fLsS --retry 2 --proto '=https' -o "$archive" \
    'https://codeload.github.com/Genymobile/gnirehtet/zip/refs/tags/v2.5.1'
fi
echo "e6fe8749581b0e96b19f1409a14dd0320fb582c008c69b83082557f9ed657494  $archive" | shasum -a 256 -c -
if [[ -n "${JAVA_HOME:-}" ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
work="$(mktemp -d "$PWD/build/host.XXXXXXXX")"
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
mkdir "$work/classes"
python3 scripts/prepare-relay.py "$archive" "$work"
javac --release 17 -encoding UTF-8 -d "$work/classes" mac/UsbHost.java "$work"/*.java
mkdir "$work/classes/META-INF"
cp LICENSE NOTICE "$work/classes/META-INF/"
jar --create --file "$work/host.jar" -C "$work/classes" .
mv "$work/host.jar" build/host.jar
