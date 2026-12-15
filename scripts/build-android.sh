#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -n "${JAVA_HOME:-}" ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
sdk="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-$HOME/Library/Android/sdk}}"
tools="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
umask 077
keys="${MACLINK_SIGNING_DIR:-$HOME/Library/Application Support/Mac USB Link/signing}"
[[ -f "$platform" && -x "$tools/apksigner" ]] || { echo "Set ANDROID_SDK_ROOT and install platforms;android-35 and build-tools;35.0.0." >&2; exit 1; }
mkdir -p "$keys" build
work="$(mktemp -d "$PWD/build/android.XXXXXXXX")"
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
mkdir "$work/classes" "$work/dex"
"$tools/aapt2" compile --dir android/res -o "$work/res.zip"
"$tools/aapt2" link -I "$platform" --manifest android/AndroidManifest.xml -o "$work/main.apk" "$work/res.zip"
javac --release 8 -Xlint:-options -encoding UTF-8 -classpath "$platform" -d "$work/classes" android/src/*.java
jar cf "$work/code.jar" -C "$work/classes" .
"$tools/d8" --min-api 29 --lib "$platform" --output "$work/dex" "$work/code.jar"
zip -q -j "$work/main.apk" "$work/dex/classes.dex"
"$tools/zipalign" -f 4 "$work/main.apk" "$work/aligned.apk"
if [[ ! -f "$keys/link.p12" ]]; then
  if [[ ! -s "$keys/password" ]]; then openssl rand -hex 32 > "$keys/password"; fi
  keytool -genkeypair -alias link -keyalg RSA -keysize 3072 -validity 10000 -storetype PKCS12 \
    -keystore "$keys/link.p12" -storepass:file "$keys/password" -dname "CN=Local USB Link"
fi
"$tools/apksigner" sign --ks "$keys/link.p12" --ks-pass "file:$keys/password" --out "$work/MacLink.apk" "$work/aligned.apk"
"$tools/apksigner" verify "$work/MacLink.apk"
mv -f "$work/MacLink.apk" build/MacLink.apk
