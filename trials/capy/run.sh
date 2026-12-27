#!/bin/bash
# Lets the sync code of Capy Reader (GPL-3.0, github.com/jocmp/capyreader) sync against a running `reader sync`.
# Usage: READER_SYNC_URL=http://localhost:8081/ READER_NAME=dev READER_APP_PASSWORD=... trials/capy/run.sh
# Capy is only downloaded into build/capy. Nothing of it belongs to this project.
set -e
cd "$(dirname "$0")/../.."
here=$PWD
capy=build/capy/src
version=8ba39b3
if [ ! -f "$capy/.ready" ]; then
  mkdir -p build/capy
  [ -d "$capy" ] || git clone -q https://github.com/jocmp/capyreader.git "$capy"
  git -C "$capy" checkout -q "$version"
  # The Android modules need an Android SDK.
  sed -i -E '/include\(":(app|bench)"\)/d' "$capy/settings.gradle.kts"
  sed -i -E '/com\.android\.|google-services|crashlytics|compose\.compiler/d' "$capy/build.gradle.kts"
  touch "$capy/.ready"
fi
command cp -f trials/capy/ReaderTrial.kt "$capy/capy/src/test/java/com/jocmp/capy/accounts/reader/"
cd "$capy"
./gradlew -q :capy:test --tests '*ReaderTrial*' --rerun -Dorg.gradle.jvmargs=-Xmx2g "$@" || code=$?
python3 -I - "$here/$capy/capy/build/test-results/test" <<'P'
import glob, sys, xml.etree.ElementTree as X
for f in glob.glob(sys.argv[1] + '/*ReaderTrial*.xml'):
    r = X.parse(f).getroot()
    print((r.findtext('system-out') or '').strip())
    for c in r.iter('testcase'):
        bad = c.find('failure')
        print(c.get('name'), 'ok' if bad is None else 'FAILED: ' + bad.get('message', '')[:600])
P
exit ${code:-0}
